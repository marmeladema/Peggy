class Tree:
	"""
	Part of the input matched by a rule.

	`rule` is the name of this rule (None for the other nodes of a JSON grammar
	which are told to create a tree), `start` and `end` the matched positions, and
	`children` a tuple of the trees found inside.
	"""
	__slots__ = ('rule', 'start', 'end', 'children')

	def __init__(self, rule, start, end, children = ()):
		self.rule = rule
		self.start = start
		self.end = end
		self.children = children

	def __repr__(self):
		# without the children, as trees can be deep
		return '<Tree {}[{}:{}], {} children>'.format(
		    self.rule, self.start, self.end, len(self.children)
		)


class Result:
	"""
	What a rule matched at the start of the input.

	`error` tells whether it failed to match, and `length` how many characters it
	matched otherwise. `nodes` has the trees it created: one, or none if this rule
	does not create any. `furthest` is the last position where something could not
	be matched, which is usually where the input is wrong, and `count` the number
	of steps made by the engine. A whole token can take a single one.
	"""
	__slots__ = ('error', 'length', 'nodes', 'furthest', 'count')

	def __init__(self, error, length, nodes, furthest, count):
		self.error = error
		self.length = length
		self.nodes = nodes
		self.furthest = furthest
		self.count = count

	def __repr__(self):
		return '<Result error={} length={} nodes={} furthest={}>'.format(
		    self.error, self.length, self.nodes, self.furthest
		)


def astdata(node, data):
	return data[node.start:node.end]


def astprint(node, data, indent = 0):
	# not recursive, as trees can be deeper than what Python allows
	todo = [(node, indent)]
	while todo:
		node, indent = todo.pop()
		line = '   ' * (indent - 1) + '+--' if indent else ''
		line += '{}[{}:{}]'.format(node.rule or '', node.start, node.end)
		if not node.children:
			line += '<' + repr(astdata(node, data)) + '>'
		print(line)
		for child in reversed(node.children):
			todo.append((child, indent + 1))
