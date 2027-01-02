"""
Typed version of the JSON description of a grammar, made to be executed.

Each node only does one thing: a JSON node which is repeated, has a predicate or
creates a tree is represented by several of them. Everything which does not depend
on the input is decided here rather than while parsing.
"""
import enum

from .chars import CharacterSet


class Mode(enum.IntEnum):
	"""
	What to do with the trees found inside a node, by order of priority.
	"""
	# put them in a new tree
	BUILD = 0
	# same, unless there is a single one
	PRUNE = 1
	# give them to the parent
	SKIP = 2
	# forget them
	VOID = 3


class Node:
	"""
	`first` tells which characters can start a match, or is None if this is not
	known or if the node can match nothing.
	"""
	__slots__ = ('first', )

	def __init__(self):
		self.first = None


class Text(Node):
	__slots__ = ('text', )

	def __init__(self, text):
		super().__init__()
		self.text = text


class CaselessText(Node):
	__slots__ = ('text', 'length')

	def __init__(self, text):
		super().__init__()
		self.text = text.lower()
		self.length = len(text)


class Characters(Node):
	__slots__ = ('characters', )

	def __init__(self, range):
		super().__init__()
		self.characters = CharacterSet(range)


class AnyCharacter(Node):
	__slots__ = ()


class Sequence(Node):
	__slots__ = ('nodes', )

	def __init__(self, nodes):
		super().__init__()
		self.nodes = nodes


class Alternatives(dict):
	"""
	Which ones of several choices can match something starting with a given character,
	`firsts` being the characters which can start each of them. They are only
	remembered for the most common characters.
	"""
	__slots__ = ('choices', 'firsts')

	def __init__(self, choices, firsts):
		self.choices = choices
		self.firsts = firsts

	def __missing__(self, c):
		found = tuple(
		    choice for choice, first in zip(self.choices, self.firsts)
		    if first is None or first[c]
		)
		if c <= '\xff':
			self[c] = found
		return found


class Choice(Node):
	__slots__ = ('nodes', 'alternatives')

	def __init__(self, nodes):
		super().__init__()
		self.nodes = nodes
		self.alternatives = Alternatives(nodes, [node.first for node in nodes])


class Repeat(Node):
	__slots__ = ('node', 'min', 'max')

	def __init__(self, node, min, max):
		super().__init__()
		self.node = node
		self.min = min
		self.max = max


class Predicate(Node):
	__slots__ = ('node', 'expected')

	def __init__(self, node, expected):
		super().__init__()
		self.node = node
		self.expected = expected


class Build(Node):
	"""
	Create a tree for something else than a rule.
	"""
	__slots__ = ('node', 'mode')

	def __init__(self, node, mode):
		super().__init__()
		self.node = node
		self.mode = mode


class Call(Node):
	__slots__ = ('rule', 'mode')

	def __init__(self, rule, mode):
		super().__init__()
		self.rule = rule
		self.mode = mode


class Fragment(Node):
	"""
	Anything which does not create trees, matched by a function of matchers.py.
	"""
	__slots__ = ('match', )

	def __init__(self, match, first):
		super().__init__()
		self.match = match
		self.first = first


class Rule:
	"""
	`recursive` has the rules which can call this one at the same position and be
	called by it, and `retried` tells whether its results are worth to be cached.

	`match` is a function of matchers.py which does the same as `node`, if there is
	one. Unless the rule is `treeless`, it can only be used where trees are forgotten.
	"""
	__slots__ = (
	    'name', 'index', 'mode', 'node', 'recursive', 'retried', 'match', 'treeless'
	)

	def __init__(self, name, index, mode):
		self.name = name
		self.index = index
		self.mode = mode
		self.node = None
		self.recursive = ()
		self.retried = False
		self.match = None
		self.treeless = False


def compile_node(data, rules, void = False):
	"""
	Typed version of a JSON node. Nothing inside creates trees if `void` is set.
	"""
	kind = data['type']
	mode = Mode[data['ast']]
	if void or kind == 'RANGE':
		mode = Mode.VOID
	void = mode is Mode.VOID

	if kind == 'STRING':
		node = Text(data['data'])
	elif kind == 'STRINGI':
		node = CaselessText(data['data'])
	elif kind == 'RANGE':
		node = Characters(data['data'])
	elif kind == 'WILDCARD':
		node = AnyCharacter()
	elif kind == 'SEQUENCE':
		nodes = tuple(compile_node(child, rules, void) for child in data['data'])
		node = Sequence(nodes) if nodes else Text('')
	elif kind == 'CHOICE':
		node = Choice(
		    tuple(compile_node(child, rules, void) for child in data['data'])
		)
	elif kind == 'CALL':
		rule = rules[data['data']]
		node = Call(rule, max(mode, rule.mode))
	else:
		raise ValueError('Invalid node type {}'.format(kind))

	first = None
	if 'lookahead' in data:
		first = CharacterSet(data['lookahead'])
	if kind != 'CALL' and mode in (Mode.BUILD, Mode.PRUNE):
		node = Build(node, mode)
	if data.get('min', 1) != 1 or data.get('max', 1) != 1:
		node = Repeat(node, data.get('min', 1), data.get('max', 1))
	node.first = first
	if 'predicate' in data:
		node = Predicate(node, data['predicate'])
	return node


def compile_grammar(grammar, recursive, retried):
	"""
	Rules of a JSON grammar by name.

	`recursive` has the names of the mutually recursive rules of each one, and
	`retried` those of the rules to cache.
	"""
	rules = {
	    name: Rule(name, index, Mode[rule['ast']])
	    for index, (name, rule) in enumerate(grammar.items())
	}
	for name, rule in rules.items():
		if grammar[name]['type'] != 'RULE':
			raise ValueError('{} is not a rule'.format(name))
		rule.node = compile_node(grammar[name]['data'], rules)
		rule.recursive = tuple(rules[other] for other in recursive[name])
		rule.retried = name in retried
	return rules
