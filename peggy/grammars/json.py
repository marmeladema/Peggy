import functools

import peggy
from .text import unescape


def scalar2json(ast, data):
	text = peggy.astdata(ast, data)
	if ast.rule == 'String':
		assert (text[0] == '"' and text[-1] == '"')
		return unescape(text[1:-1])
	elif ast.rule == 'Number':
		try:
			return int(text)
		except ValueError:
			return float(text)
	elif ast.rule == 'Literal':
		if text == 'true':
			return True
		elif text == 'false':
			return False
		elif text == 'null':
			return None
		else:
			raise RuntimeError('Invalid literal {}'.format(text))
	else:
		raise RuntimeError('Invalid node type {}'.format(ast.rule))


def node2json(ast, data):
	# Not recursive, as values can be nested deeper than what Python allows:
	# objects and arrays are stored while still empty, and filled afterwards.
	result = []
	# nodes to convert, along with the function which stores their value
	todo = [(ast, result.append)]
	while todo:
		node, store = todo.pop()
		children = []
		if node.rule == 'Object':
			value = {}
			for member in node.children:
				assert (member.rule == 'Member')
				key, item = member.children
				assert (key.rule == 'String')
				key = scalar2json(key, data)
				children.append(
				    (item, functools.partial(value.__setitem__, key))
				)
		elif node.rule == 'Array':
			value = []
			for item in node.children:
				children.append((item, value.append))
		else:
			value = scalar2json(node, data)
		store(value)
		todo.extend(reversed(children))
	return result[0]


def grammar2json(ast, data):
	assert (ast.rule == 'Json')
	assert (len(ast.children) == 1)
	return node2json(ast.children[0], data)
