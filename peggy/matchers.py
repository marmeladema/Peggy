"""
Python functions matching the parts of a grammar which do not create any tree,
such as spaces, comments and the inside of tokens.

The engine has to remember what it is doing on a stack of its own, which takes
longer than matching a few characters. Here, each node is a function calling those
of its children instead: matching a whole token is then a single step of the engine.

Three properties must be kept:

* The depth of these calls does not depend on the input. Recursive rules are never
  converted, and what is nested deeper than MAX_DEPTH is left to the engine.
* Results of rules are cached when the engine does it, in the same place. The only
  exceptions are faster than looking for a result: rules made of a single test, and
  those which are repeated by match_span() and the two functions after it.
* The furthest failure is the one that the engine would have found.

Functions are given the text, the position and the state of the engine, and return
the end of the match or FAILED. They must not remember anything about the input, as
they are shared by everything which is parsed.
"""
import sys

from .chars import CharacterSet, Range, case_variants
from .engine import FAILED
from .nodes import (
    Alternatives, AnyCharacter, Build, Call, CaselessText, Characters, Choice,
    Fragment, Mode, Predicate, Repeat, Sequence, Text
)

# Python allows 1000 nested calls by default, including those of the program which
# uses Peggy. Real grammars do not need more than about 20.
MAX_DEPTH = 50

FAILURE = (FAILED, ())


def covers(first, characters):
	return first.range == characters or not characters.difference(first.range)


class Matcher:
	"""
	How to match a node with a function.

	`depth` is the number of nested calls it takes, and `treeless` tells whether the
	node never creates trees. If it can, the function is only valid where they are
	forgotten. With any character out of `guarded`, unless it is None, the function
	fails right away and only notes its position.

	The other attributes are for nodes simple enough to be repeated quickly, and are
	None for the others:

	* `plain`: characters accepted by a node which only tests the next one.
	* `single`: same for '!x y', where x can also note failures.
	* `decisive`: characters with which the node always succeeds. With any other one,
	  it fails right away like `guarded` nodes.
	* `text`: what is matched, if it is always the same.
	* `until`: x if the node is "!'x' .".
	* `excluded`: matcher of x if the node is '!x'.
	"""
	__slots__ = (
	    'function', 'depth', 'treeless', 'guarded', 'plain', 'single', 'decisive',
	    'text', 'until', 'excluded'
	)

	def __init__(self, function, children = (), guarded = None):
		self.function = function
		self.depth = 1 + max((child.depth for child in children), default = 0)
		self.treeless = all(child.treeless for child in children)
		self.guarded = guarded
		self.plain = None
		self.single = None
		self.decisive = None
		self.text = None
		self.until = None
		self.excluded = None

	def copy(self):
		result = Matcher(self.function)
		for name in self.__slots__:
			setattr(result, name, getattr(self, name))
		return result

	def wrap(self, function):
		"""
		Same matcher inside another function which gives the same result.
		"""
		result = self.copy()
		result.function = function
		result.depth += 1
		return result

	def guard(self, first):
		"""
		Same matcher, which also fails right away if the next character is not in
		`first`.
		"""
		if first is None:
			return self
		if self.guarded is not None and covers(first, self.guarded):
			return self
		result = self.wrap(match_first(self.function, first))
		result.guarded = first.range
		# the lookahead of a grammar written as JSON can be more strict than the node
		for name in ('plain', 'single', 'decisive'):
			characters = getattr(self, name)
			if characters is not None and not covers(first, characters):
				setattr(result, name, None)
		result.text = None
		result.until = None
		return result


def match_characters(characters):
	def match(text, position, state):
		if position < len(text) and characters[text[position]]:
			return position + 1
		if position > state.furthest:
			state.furthest = position
		return FAILED

	return match


def match_any(text, position, state):
	if position < len(text):
		return position + 1
	if position > state.furthest:
		state.furthest = position
	return FAILED


def match_text(expected):
	length = len(expected)

	def match(text, position, state):
		if text.startswith(expected, position):
			return position + length
		if position > state.furthest:
			state.furthest = position
		return FAILED

	return match


def match_caseless(expected, length):
	def match(text, position, state):
		end = position + length
		if text[position:end].lower() == expected:
			return end
		if position > state.furthest:
			state.furthest = position
		return FAILED

	return match


def match_sequence(functions):
	def match(text, position, state):
		for function in functions:
			position = function(text, position, state)
			if position == FAILED:
				break
		return position

	return match


def match_choice(functions, alternatives):
	def match(text, position, state):
		candidates = functions
		if position < len(text):
			candidates = alternatives[text[position]]
		for function in candidates:
			end = function(text, position, state)
			if end != FAILED:
				return end
		if not candidates and position > state.furthest:
			state.furthest = position
		return FAILED

	return match


def match_predicate(function, expected):
	def match(text, position, state):
		if (function(text, position, state) != FAILED) is expected:
			return position
		return FAILED

	return match


def match_repeat(function, minimum, maximum):
	def match(text, position, state):
		count = 0
		while True:
			end = function(text, position, state)
			if end > position:
				position = end
				count += 1
				if count < maximum:
					continue
			elif end != FAILED:
				# this can be repeated as much as needed
				count = max(count + 1, minimum)
			return position if count >= minimum else FAILED

	return match


def match_span(characters, minimum, maximum):
	"""
	Repeat a single test.
	"""
	def match(text, position, state):
		end = position
		last = min(len(text), position + maximum)
		while end < last and characters[text[end]]:
			end += 1
		count = end - position
		if count < maximum and end > state.furthest:
			state.furthest = end
		return end if count >= minimum else FAILED

	return match


def match_single_span(function, characters, minimum, maximum):
	"""
	Repeat '!x y'. The last attempts are really made, to note the same failures.
	"""
	def match(text, position, state):
		end = position
		last = min(len(text), position + maximum)
		while end < last and characters[text[end]]:
			end += 1
		if end > position:
			function(text, end - 1, state)
		count = end - position
		if count < maximum:
			function(text, end, state)
		return end if count >= minimum else FAILED

	return match


def match_until(function, expected):
	"""
	Repeat '!expected .'. The last attempt is also really made.
	"""
	def match(text, position, state):
		end = text.find(expected, position)
		if end == -1:
			end = len(text)
		# it was not found at the previous position
		if end > position and end - 1 > state.furthest:
			state.furthest = end - 1
		function(text, end, state)
		return end

	return match


def match_first(function, first):
	"""
	Fail right away if the next character cannot start a match.
	"""
	def match(text, position, state):
		if position < len(text) and not first[text[position]]:
			if position > state.furthest:
				state.furthest = position
			return FAILED
		return function(text, position, state)

	return match


def match_cached(function, first, index, treeless):
	"""
	Look for the result in the cache of the engine, and add it there. Like in the
	engine, this is not done if the next character is enough to know it.
	"""
	# the engine has to match the rule again if it needs the missing trees
	trees = () if treeless else None

	def match(text, position, state):
		if (
		    first is not None and position < len(text)
		    and not first[text[position]]
		):
			end = FAILED
		else:
			cache = state.caches[index]
			result = cache.get(position)
			if result is None:
				end = function(text, position, state)
				cache[position] = FAILURE if end == FAILED else (end, trees)
				return end
			end = result[0]
		if end == FAILED and position > state.furthest:
			state.furthest = position
		return end

	return match


def plain_matcher(characters, function = None):
	result = Matcher(
	    function or match_characters(CharacterSet(characters)), guarded = characters
	)
	result.plain = result.single = result.decisive = characters
	return result


def text_matcher(text):
	if len(text) == 1:
		return plain_matcher(Range([ord(text), ord(text)]))
	guarded = Range([ord(text[0])] * 2) if text else None
	result = Matcher(match_text(text), guarded = guarded)
	result.text = text
	return result


def sequence_matcher(matchers):
	if len(matchers) == 1:
		return matchers[0]
	result = Matcher(
	    match_sequence(tuple(matcher.function for matcher in matchers)), matchers,
	    guarded = matchers[0].guarded
	)
	excluded = matchers[0].excluded
	if len(matchers) == 2 and excluded is not None:
		plain = matchers[1].plain
		if plain is not None and excluded.decisive is not None:
			result.single = plain.difference(excluded.decisive)
		elif plain == [0, sys.maxunicode]:
			result.until = excluded.text
	return result


def choice_matcher(nodes, matchers):
	firsts = [node.first for node in nodes]
	known = None not in firsts
	# characters for which one of the alternatives is certain to succeed
	characters = Range()
	# those which can start the other alternatives
	others = []
	for first, matcher in zip(firsts, matchers):
		if (
		    matcher.plain is not None
		    and (first is None or covers(first, matcher.plain))
		):
			characters.extend(matcher.plain)
		elif known:
			others.append(first.range)
	if matchers and known and not others:
		result = plain_matcher(characters)
		result.treeless = all(matcher.treeless for matcher in matchers)
		return result

	guarded = Range()
	for first, matcher in zip(firsts, matchers):
		# alternatives are not even tried if they cannot start
		start = matcher.guarded if first is None else first.range
		if start is None:
			guarded = None
			break
		guarded.extend(start)
	functions = tuple(matcher.function for matcher in matchers)
	result = Matcher(
	    match_choice(functions, Alternatives(functions, firsts)), matchers,
	    guarded = guarded
	)
	# '\r\n' | '\r' succeeds whenever the next character is '\r'
	if known and not any(other.difference(characters) for other in others):
		result.decisive = characters
	return result


def repeat_matcher(child, minimum, maximum):
	# the engine always tries once
	maximum = max(maximum, 1)
	if child.plain is not None:
		function = match_span(CharacterSet(child.plain), minimum, maximum)
	elif child.single is not None:
		function = match_single_span(
		    child.function, CharacterSet(child.single), minimum, maximum
		)
	elif child.until is not None and minimum < 1 and maximum >= sys.maxsize:
		function = match_until(child.function, child.until)
	else:
		function = match_repeat(child.function, minimum, maximum)
	return Matcher(
	    function, (child, ), guarded = child.guarded if minimum > 0 else None
	)


def create_matcher(node, children, matchers):
	"""
	Matcher of a node, given those of its children and of the rules, or None if it
	has to be left to the engine.
	"""
	kind = type(node)
	if kind is Call:
		result = matchers.get(node.rule)
		if result is not None:
			result = result.copy()
			if node.mode is Mode.VOID:
				result.treeless = True
			elif node.mode is not Mode.SKIP:
				result.treeless = False
		return result
	if None in children:
		return None
	if kind is Text:
		return text_matcher(node.text)
	if kind is CaselessText:
		guarded = None
		if node.text:
			guarded = Range()
			guarded.extend(case_variants(node.text[0]))
		function = match_caseless(node.text, node.length)
		return Matcher(function, guarded = guarded)
	if kind is Characters:
		return plain_matcher(node.characters.range)
	if kind is AnyCharacter:
		return plain_matcher(Range([0, sys.maxunicode]), match_any)
	if kind is Choice:
		return choice_matcher(node.nodes, children)
	if kind is Sequence:
		return sequence_matcher(
		    [
		        matcher.guard(child.first)
		        for child, matcher in zip(node.nodes, children)
		    ]
		)
	child = children[0].guard(node.node.first)
	if kind is Repeat:
		return repeat_matcher(child, node.min, node.max)
	if kind is Predicate:
		# If the child creates trees, they are forgotten but the engine caches them for
		# those who need them later: let it do so.
		result = Matcher(match_predicate(child.function, node.expected), (child, ))
		if not node.expected:
			result.excluded = child
		return result
	assert kind is Build
	result = child.copy()
	result.treeless = False
	return result


def convert_sequence(nodes, converted, matchers):
	"""
	Children of a sequence for the engine, with a single node instead of several ones
	in a row which do not create trees.
	"""
	result = []
	i = 0
	while i < len(nodes):
		end = i
		while (
		    end < len(nodes) and matchers[end] is not None
		    and matchers[end].treeless
		):
			end += 1
		if end - i > 1:
			matcher = sequence_matcher(
			    [matchers[j].guard(nodes[j].first) for j in range(i, end)]
			)
			if matcher.depth <= MAX_DEPTH:
				result.append(Fragment(matcher.function, nodes[i].first))
				i = end
				continue
		end = max(end, i + 1)
		result.extend(converted[i:end])
		i = end
	return tuple(result)


def convert_node(node, matchers):
	"""
	Node to give to the engine instead of this one, and its matcher if any.
	"""
	kind = type(node)
	if kind in (Sequence, Choice):
		nodes = node.nodes
	elif kind in (Repeat, Predicate, Build):
		nodes = (node.node, )
	else:
		nodes = ()
	converted = []
	children = []
	for child in nodes:
		child, matcher = convert_node(child, matchers)
		converted.append(child)
		children.append(matcher)

	matcher = create_matcher(node, children, matchers)
	if matcher is not None and matcher.depth > MAX_DEPTH:
		matcher = None
	if not nodes:
		# this is already a single step
		return node, matcher
	if matcher is not None and matcher.treeless:
		return Fragment(matcher.function, node.first), matcher
	if kind is Sequence:
		result = Sequence(convert_sequence(nodes, converted, children))
	elif kind is Choice:
		result = Choice(tuple(converted))
	elif kind is Repeat:
		result = Repeat(converted[0], node.min, node.max)
	elif kind is Predicate:
		result = Predicate(converted[0], node.expected)
	else:
		result = Build(converted[0], node.mode)
	result.first = node.first
	return result, matcher


def convert_rules(rules):
	"""
	Use functions wherever it is possible in some rules, which must be given after
	those they call. This cannot be the case of recursive rules: as at least one of
	the rules that they call is not known yet, they are left to the engine.
	"""
	matchers = {}
	for rule in rules:
		rule.node, matcher = convert_node(rule.node, matchers)
		if matcher is None:
			continue
		first = rule.node.first
		if rule.retried and matcher.plain is None and matcher.text is None:
			matcher = matcher.wrap(
			    match_cached(
			        matcher.function, first, rule.index, matcher.treeless
			    )
			)
			matcher.guarded = None if first is None else first.range
		else:
			matcher = matcher.guard(first)
		if matcher.depth <= MAX_DEPTH:
			matchers[rule] = matcher
			rule.match = matcher.function
			rule.treeless = matcher.treeless
