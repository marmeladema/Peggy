import sys

from .chars import Range, case_variants


class AmbiguityWarning(UserWarning):
	pass


def is_nullable(node, rules):
	"""
	Whether a node can succeed without consuming any input, `rules` being the
	names of the rules which are known to do so.
	"""
	if node.get('min', 1) == 0 or 'predicate' in node:
		return True
	if node['type'] == 'RULE':
		return is_nullable(node['data'], rules)
	if node['type'] == 'CALL':
		return node['data'] in rules
	if node['type'] == 'SEQUENCE':
		return all(is_nullable(child, rules) for child in node['data'])
	if node['type'] == 'CHOICE':
		return any(is_nullable(child, rules) for child in node['data'])
	return False


def nullable_rules(grammar):
	rules = set()
	while True:
		found = {name for name in grammar if is_nullable(grammar[name], rules)}
		if found == rules:
			return rules
		rules = found


def edge(children, nullable):
	"""
	Indexes of the children which can be the first one to consume some input.
	"""
	for i, child in enumerate(children):
		if 'predicate' not in child:
			yield i
		if not is_nullable(child, nullable):
			break


def edge_calls(node, nullable, last):
	"""
	Names of the rules which a node can directly call at its start, or at its
	end if `last` is set.
	"""
	if 'predicate' in node:
		return set()
	if node['type'] == 'CALL':
		return {node['data']}
	if node['type'] == 'RULE':
		return edge_calls(node['data'], nullable, last)
	if node['type'] == 'CHOICE':
		children = node['data']
	elif node['type'] == 'SEQUENCE':
		children = node['data'][::-1] if last else node['data']
		children = [children[i] for i in edge(children, nullable)]
	else:
		return set()
	return set().union(
	    *(edge_calls(child, nullable, last) for child in children)
	)


def closure(calls):
	"""
	Extend the calls made by each rule with those made by the called rules.
	"""
	result = {}
	for name in calls:
		seen = set()
		todo = [name]
		while todo:
			for called in calls[todo.pop()] - seen:
				seen.add(called)
				todo.append(called)
		result[name] = seen
	return result


def start_nodes(node, nullable):
	"""
	Calls which a node can directly make at its own position.

	Unlike edge_calls(), this includes those made by predicates.
	"""
	if node['type'] == 'CALL':
		yield node
	elif node['type'] == 'RULE':
		yield from start_nodes(node['data'], nullable)
	elif node['type'] in ('SEQUENCE', 'CHOICE'):
		for child in node['data']:
			yield from start_nodes(child, nullable)
			if node['type'] == 'SEQUENCE' and not is_nullable(child, nullable):
				break


def start_calls(node, nullable):
	"""
	Names of the rules which a node can directly call at its own position.
	"""
	return {call['data'] for call in start_nodes(node, nullable)}


def mutually_recursive_rules(grammar):
	"""
	For each rule, names of the rules which it can call at its own position and
	which can do the same with it. Empty unless the rule is left-recursive.
	"""
	nullable = nullable_rules(grammar)
	reached = closure(
	    {name: start_calls(rule, nullable) for name, rule in grammar.items()}
	)
	return {
	    name: {other for other in reached[name] if name in reached[other]}
	    for name in grammar
	}


def outer_sequences(node, nullable):
	"""
	Sequences which can be all that a node matches.

	Others are delimited by what surrounds them: '[' (S ',' S) ']'.
	"""
	if 'predicate' in node:
		return
	if node['type'] == 'RULE':
		yield from outer_sequences(node['data'], nullable)
	elif node['type'] == 'CHOICE':
		for child in node['data']:
			yield from outer_sequences(child, nullable)
	elif node['type'] == 'SEQUENCE':
		children = node['data']
		yield children
		for i, child in enumerate(children):
			others = children[:i] + children[i + 1:]
			if all(is_nullable(other, nullable) for other in others):
				yield from outer_sequences(child, nullable)


def ambiguous_rules(grammar):
	"""
	Names of the rules which can call themselves at both ends of a sequence.

	This is the case of S <- S '-' S | N. Nothing tells how 1-2-3 has to be
	grouped, and the engine gives 1-(2-3) as the last call matches all it can.
	"""
	nullable = nullable_rules(grammar)
	reached = [
	    closure(
	        {
	            name: edge_calls(rule, nullable, last)
	            for name, rule in grammar.items()
	        }
	    ) for last in (False, True)
	]

	def reaches(name, node, last):
		calls = edge_calls(node, nullable, last)
		return name in calls or any(name in reached[last][c] for c in calls)

	def is_ambiguous(name, children):
		count = len(children)
		starts = [
		    i for i in edge(children, nullable)
		    if reaches(name, children[i], False)
		]
		ends = [
		    count - 1 - i for i in edge(children[::-1], nullable)
		    if reaches(name, children[count - 1 - i], True)
		]
		# a single child at both ends is not ambiguous by itself
		return bool(starts and ends) and min(starts) < max(ends)

	return [
	    name for name, rule in grammar.items() if
	    any(
	        is_ambiguous(name, children)
	        for children in outer_sequences(rule, nullable)
	    )
	]


def first_chars(node, rules, predicates = False):
	"""
	Whether a node can succeed without consuming any input, and the characters
	which can start a match that does consume some.

	`rules` holds the same properties for every rule. If `predicates` is set,
	also include the characters which can start a match of a predicate.
	"""
	nullable = False
	first = Range()
	if node['type'] == 'RULE':
		nullable, chars = first_chars(node['data'], rules, predicates)
		first.extend(chars)
	elif node['type'] == 'SEQUENCE':
		nullable = True
		for child in node['data']:
			nullable, chars = first_chars(child, rules, predicates)
			first.extend(chars)
			if not nullable:
				break
	elif node['type'] == 'CHOICE':
		for child in node['data']:
			child_nullable, chars = first_chars(child, rules, predicates)
			first.extend(chars)
			nullable = nullable or child_nullable
	elif node['type'] == 'RANGE':
		first.extend(Range(node['data']))
	elif node['type'] == 'STRING':
		first.append(ord(node['data'][0]))
	elif node['type'] == 'STRINGI':
		first.extend(case_variants(node['data'][0]))
	elif node['type'] == 'CALL':
		nullable, chars = rules[node['data']]
		first.extend(chars)
	elif node['type'] == 'WILDCARD':
		first.add(0, sys.maxunicode)
	else:
		raise RuntimeError('Invalid node type {}'.format(node['type']))

	if 'predicate' in node:
		# predicates never consume anything
		return True, first if predicates else Range()
	return nullable or node.get('min', 1) == 0, first


def first_chars_of_rules(grammar, predicates = False):
	# Rules can be recursive: start by assuming that they never match, and
	# iterate until nothing new is discovered.
	rules = {name: (False, Range()) for name in grammar}
	changed = True
	while changed:
		changed = False
		for name, rule in grammar.items():
			result = first_chars(rule, rules, predicates)
			if result != rules[name]:
				rules[name] = result
				changed = True
	return rules


def all_calls(node):
	"""
	Names of all the rules which a node can directly call.
	"""
	if node['type'] == 'CALL':
		return {node['data']}
	if node['type'] == 'RULE':
		return all_calls(node['data'])
	if node['type'] in ('SEQUENCE', 'CHOICE'):
		return set().union(*map(all_calls, node['data']))
	return set()


def retried_rules(grammar):
	"""
	Names of the rules which can be matched several times at the same position.


	It requires to go back after having started to match a node, and that what
	is tried next does not fail right away. Going back is harmless whenever the
	next character is enough to tell which one of them can match.
	"""
	rules = first_chars_of_rules(grammar, predicates = True)
	called = closure({name: all_calls(rule) for name, rule in grammar.items()})
	# characters which can be found after each rule
	follows = {name: Range() for name in grammar}
	retried = set()

	def union(*ranges):
		result = Range()
		for r in ranges:
			result.extend(r)
		return result

	def first(node):
		return first_chars(node, rules, True)

	def go_back(node, chars):
		# after a failure of node, something starting with chars is tried
		if first(node)[1].overlaps(chars):
			for name in all_calls(node):
				retried.add(name)
				retried.update(called[name])

	def visit(node, follow):
		if 'predicate' in node:
			go_back(node, follow)
			follow = Range()
		if node.get('min', 1) == 0 or node.get('max', 1) > 1:
			go_back(node, follow)
			if node.get('max', 1) > 1:
				follow = union(follow, first(node)[1])
		if node['type'] == 'CALL':
			follows[node['data']] = union(follows[node['data']], follow)
		elif node['type'] == 'SEQUENCE':
			for child in reversed(node['data']):
				visit(child, follow)
				nullable, chars = first(child)
				follow = union(chars, follow) if nullable else chars
		elif node['type'] == 'CHOICE':
			others = Range()
			for child in reversed(node['data']):
				go_back(child, others)
				visit(child, follow)
				nullable, chars = first(child)
				others = union(others, chars, follow if nullable else [])

	while True:
		previous = dict(follows)
		for name, rule in grammar.items():
			visit(rule['data'], follows[name])
		if follows == previous:
			break

	# the content of left-recursive rules is matched until it stops growing
	for name, others in mutually_recursive_rules(grammar).items():
		if others:
			retried |= called[name]
	return retried


# limits on the steps made to compare an attempt with what is tried instead, and
# on all the work done for a grammar, which could otherwise be very slow
COMPARED = 100
COMPARED_TOTAL = 500000


class SharedRules:
	"""
	Find the rules which are matched again when going back.

	After a failed attempt, what is tried next is compared with it from the same
	position, and then for as long as both of them start with the same thing. In
	`A B 'x' | A B 'y'`, this finds A and B.

	This is a prediction: rules can be missing, for example when the attempts reach
	the same position in different ways, and others may be useless.

	What remains to be matched is a pair made of a node and of what follows it. At
	its end, there is the name of the rule it belongs to, or None to stop there.

	`found` has the names of the rules. Some can first be matched by a call whose
	trees are forgotten, then by another one which needs them, as in
	`!(A 'x') A`: `kept` has their names for each of the former calls, whose nodes
	are given by their identity.
	"""

	def __init__(self, grammar):
		self.grammar = grammar
		self.nullable = nullable_rules(grammar)
		self.first = first_chars_of_rules(grammar, predicates = True)
		self.starts = closure(
		    {
		        name: start_calls(rule, self.nullable)
		        for name, rule in grammar.items()
		    }
		)
		self.found = set()
		self.kept = {}
		# calls whose trees are forgotten, by identity
		self.void = set()
		for rule in grammar.values():
			self.find_void(rule['data'], False)
		self.steps = 0
		# Results are kept by identity, as nodes cannot be keys. Each has its node
		# too, for its identity not to be used by another one.
		self.chars_cache = {}
		self.calls_cache = {}
		self.singles = {}
		self.same_cache = {}
		# characters which can be found after each rule
		self.after = {}
		# original of the nodes which had to be copied
		self.copies = {}
		# what follows each call, by rule
		self.follows = {name: [] for name in grammar}
		for name, rule in grammar.items():
			self.visit(rule['data'], name, self.add_follow)
		for name, rule in grammar.items():
			self.visit(rule['data'], name, self.go_back)
		for name, others in mutually_recursive_rules(grammar).items():
			if others:
				# matched until it stops growing
				self.enter((grammar[name]['data'], None), set(grammar) - others)

	def find_void(self, node, void):
		void = void or node['ast'] == 'VOID'
		if node['type'] == 'CALL':
			if void or self.grammar[node['data']]['ast'] == 'VOID':
				self.void.add(id(node))
		elif node['type'] in ('SEQUENCE', 'CHOICE'):
			for child in node['data']:
				self.find_void(child, void)

	def add_follow(self, node, rest):
		if node['type'] == 'CALL':
			self.follows[node['data']].append((node, rest))

	def go_back(self, node, rest):
		if node['type'] == 'CHOICE':
			children = node['data']
			for i, child in enumerate(children):
				if all_calls(child):
					for other in children[i + 1:]:
						if self.steps >= COMPARED_TOTAL:
							return
						self.compare(child, (other, rest))
		if node.get('min', 1) == 0 or node.get('max', 1) > 1 or 'predicate' in node:
			if all_calls(node):
				self.compare(self.single(node), rest)

	def visit(self, node, rest, func):
		"""
		Call a function for each node inside another one, with what follows it.
		"""
		func(node, rest)
		if 'predicate' in node:
			rest = None
		if node['type'] == 'CHOICE':
			for child in node['data']:
				self.visit(child, rest, func)
		elif node['type'] == 'SEQUENCE':
			for child in reversed(node['data']):
				self.visit(child, rest, func)
				rest = (child, rest)

	def compare(self, node, rest):
		"""
		Compare a failed attempt to match a node with what is tried instead.
		"""
		if self.steps >= COMPARED_TOTAL:
			return
		self.steps += 1
		if not self.first_chars(node)[1].overlaps(self.chars(rest)):
			return
		# Besides what remains to be matched on both sides, this has the rules
		# which were replaced by their content on the left, the call which makes
		# the trees on the left to be forgotten if there is one, and whether those
		# on the right are.
		todo = [((node, None), rest, frozenset(), None, False)]
		count = 0
		while todo and count < COMPARED and self.steps < COMPARED_TOTAL:
			count += 1
			self.steps += 1
			left, right, inside, origin, void = todo.pop()
			# predicates do not move, but what they match is matched as well
			while isinstance(left, tuple) and 'predicate' in left[0]:
				content = (self.single(left[0]), None)
				todo.append((content, right, inside, origin, void))
				left = left[1]
			while isinstance(right, tuple) and 'predicate' in right[0]:
				content = (self.single(right[0]), None)
				todo.append((left, content, inside, origin, void))
				right = right[1]
			if not isinstance(left, tuple) or right is None:
				continue
			if isinstance(right, str):
				self.steps += len(self.follows[right])
				for call, follow in self.follows[right]:
					# both sides are inside this call, until its end on the right
					outer = call if id(call) in self.void else origin
					todo.append((left, follow, inside, outer, False))
				continue
			starts = self.reached(left) | inside
			if not starts and not all_calls(left[0]) and not left[1]:
				continue
			needed = self.enter(right, starts, void)
			if needed:
				self.keep(left, origin, needed)
			if self.same_length(left[0], right[0]):
				todo.append((left[1], right[1], frozenset(), origin, void))
				continue
			# look inside the one which can start with the other, except for what
			# was already matched
			if right[0]['type'] != 'CALL' or right[0]['data'] not in starts:
				inner = void or self.original(right[0]) in self.void
				for item in self.expand(right, left[0]):
					todo.append((left, item, inside, origin, inner))
			if left[0]['type'] == 'CALL':
				inside |= {left[0]['data']}
				if origin is None and self.original(left[0]) in self.void:
					origin = left[0]
			for item in self.expand(left, right[0]):
				todo.append((item, right, inside, origin, void))

	def original(self, node):
		"""
		Identity of a node in the grammar.
		"""
		return id(self.copies.get(id(node), (None, node))[1])

	def keep(self, rest, origin, needed):
		"""
		Remember that the trees of some rules will be needed after an attempt.
		"""
		if origin is not None:
			self.kept.setdefault(self.original(origin), set()).update(needed)
			return
		# find the calls which make them to be forgotten
		seen = set()
		todo = list(self.leading(rest))
		while todo and self.steps < COMPARED_TOTAL:
			self.steps += 1
			call = todo.pop()
			name = call['data']
			if self.original(call) in self.void:
				self.steps += len(needed)
				names = needed & self.starts[name]
				if name in needed:
					names.add(name)
				if names:
					self.kept.setdefault(self.original(call), set()).update(names)
			elif name not in seen:
				seen.add(name)
				todo.extend(self.calls(self.grammar[name]))

	def leading(self, rest):
		"""
		Calls which can be made at the current position.
		"""
		while isinstance(rest, tuple) and self.steps < COMPARED_TOTAL:
			self.steps += 1
			yield from self.calls(rest[0])
			if not self.first_chars(rest[0])[0]:
				break
			rest = rest[1]

	def calls(self, node):
		if id(node) not in self.calls_cache:
			calls = list(start_nodes(node, self.nullable))
			self.calls_cache[id(node)] = (node, calls)
		return self.calls_cache[id(node)][1]

	def first_chars(self, node):
		if id(node) not in self.chars_cache:
			chars = first_chars(node, self.first, True)
			self.chars_cache[id(node)] = (node, chars)
		return self.chars_cache[id(node)][1]

	def single(self, node):
		"""
		A node without its repetition nor its predicate.
		"""
		if not is_repeated(node) and 'predicate' not in node:
			return node
		if id(node) not in self.singles:
			copy = {
			    key: value
			    for key, value in node.items()
			    if key not in ('min', 'max', 'predicate')
			}
			self.singles[id(node)] = (node, copy)
			self.copies[id(copy)] = (copy, node)
		return self.singles[id(node)][1]

	def same_length(self, left, right):
		"""
		Whether what two nodes match has the same length, if both can match.
		"""
		key = (id(left), id(right))
		if key not in self.same_cache:
			same = left == right or self.same_chars(left, right)
			self.same_cache[key] = (left, right, same)
		return self.same_cache[key][2]

	def same_chars(self, left, right):
		lengths = []
		for node in (left, right):
			if is_repeated(node):
				return False
			if node['type'] in ('STRING', 'STRINGI'):
				lengths.append(len(node['data']))
			elif node['type'] in ('RANGE', 'WILDCARD'):
				lengths.append(1)
			else:
				return False
		return (
		    lengths[0] == lengths[1]
		    and self.first_chars(left)[1].overlaps(self.first_chars(right)[1])
		)

	def expand(self, rest, other):
		"""
		Replace the first node by its content, if `other` can be found there.
		"""
		node, rest = rest
		if is_repeated(node):
			return
		if node['type'] == 'CALL':
			name = node['data']
			if name in self.starts[name]:
				return
			if other['type'] == 'CALL' and other['data'] not in self.starts[name]:
				return
			yield (self.grammar[name]['data'], rest)
		elif node['type'] == 'CHOICE':
			for child in node['data']:
				yield (child, rest)
		elif node['type'] == 'SEQUENCE':
			for child in reversed(node['data']):
				rest = (child, rest)
			yield rest

	def chars(self, rest):
		"""
		Characters which can be found at the start of what remains.
		"""
		result = Range()
		while isinstance(rest, tuple):
			self.steps += 1
			nullable, chars = self.first_chars(rest[0])
			result.extend(chars)
			if not nullable:
				return result
			rest = rest[1]
		if rest is not None:
			result.extend(self.chars_after(rest))
		return result

	def chars_after(self, name):
		if name in self.after:
			return self.after[name]
		result = Range()
		seen = {name}
		todo = [name]
		while todo and self.steps < COMPARED_TOTAL:
			for call, rest in self.follows[todo.pop()]:
				self.steps += 1
				while isinstance(rest, tuple):
					self.steps += 1
					nullable, chars = self.first_chars(rest[0])
					result.extend(chars)
					if not nullable:
						break
					rest = rest[1]
				else:
					if rest is not None and rest not in seen:
						seen.add(rest)
						todo.append(rest)
		self.after[name] = result
		return result

	def reached(self, rest):
		"""
		Names of all the rules which can be called at the current position.
		"""
		result = set()
		for call in self.leading(rest):
			result.add(call['data'])
			result |= self.starts[call['data']]
		return result

	def enter(self, rest, rules, void = False):
		"""
		Find the first of some rules on each way to call them at the current
		position: those they call are not matched again if they are cached.

		Returns the names of those whose trees are needed.
		"""
		needed = set()
		seen = set()
		todo = [(call, void) for call in self.leading(rest)]
		while todo and self.steps < COMPARED_TOTAL:
			self.steps += 1
			call, void = todo.pop()
			name = call['data']
			void = void or self.original(call) in self.void
			if name in rules:
				self.found.add(name)
				if not void:
					needed.add(name)
			elif (name, void) not in seen:
				seen.add((name, void))
				for inner in self.calls(self.grammar[name]):
					todo.append((inner, void))
		return needed


def is_repeated(node):
	return 'min' in node or 'max' in node
