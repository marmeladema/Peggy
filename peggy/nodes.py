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
	Nodes which can match something starting with a given character. They are only
	remembered for the most common characters.
	"""
	__slots__ = ('nodes', )

	def __init__(self, nodes):
		self.nodes = nodes

	def __missing__(self, c):
		found = tuple(
		    node for node in self.nodes if node.first is None or node.first[c]
		)
		if c <= '\xff':
			self[c] = found
		return found


class Choice(Node):
	__slots__ = ('nodes', 'alternatives')

	def __init__(self, nodes):
		super().__init__()
		self.nodes = nodes
		self.alternatives = Alternatives(nodes)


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
	"""
	If the trees are forgotten, `kept` has the rules which will be matched again at
	the same position by something which needs their trees.
	"""
	__slots__ = ('rule', 'mode', 'kept')

	def __init__(self, rule, mode, kept = frozenset()):
		super().__init__()
		self.rule = rule
		self.mode = mode
		self.kept = kept


class Rule:
	"""
	`recursive` has the rules which can call this one at the same position and be
	called by it. `retried` tells whether it can be matched several times at the
	same position, and `shared` whether this is likely.
	"""
	__slots__ = (
	    'name', 'index', 'mode', 'node', 'recursive', 'retried', 'shared'
	)

	def __init__(self, name, index, mode):
		self.name = name
		self.index = index
		self.mode = mode
		self.node = None
		self.recursive = ()
		self.retried = False
		self.shared = False


def compile_node(data, rules, kept, void = False):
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
		nodes = tuple(
		    compile_node(child, rules, kept, void) for child in data['data']
		)
		node = Sequence(nodes) if nodes else Text('')
	elif kind == 'CHOICE':
		node = Choice(
		    tuple(
		        compile_node(child, rules, kept, void) for child in data['data']
		    )
		)
	elif kind == 'CALL':
		rule = rules[data['data']]
		names = kept.get(id(data), ())
		node = Call(
		    rule, max(mode, rule.mode), frozenset(rules[name] for name in names)
		)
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


def compile_grammar(grammar, recursive, retried, shared = (), kept = {}):
	"""
	Rules of a JSON grammar by name.

	`recursive` has the names of the mutually recursive rules of each one, and
	`retried` and `shared` those of the rules which can be matched several times at
	the same position, and which are likely to be. `kept` has the names of the
	rules whose trees will be needed, by identity of the calls which forget them.
	"""
	rules = {
	    name: Rule(name, index, Mode[rule['ast']])
	    for index, (name, rule) in enumerate(grammar.items())
	}
	for name, rule in rules.items():
		if grammar[name]['type'] != 'RULE':
			raise ValueError('{} is not a rule'.format(name))
		rule.node = compile_node(grammar[name]['data'], rules, kept)
		rule.recursive = tuple(rules[other] for other in recursive[name])
		rule.retried = name in retried
		rule.shared = name in shared
	return rules
