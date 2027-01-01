import re
import warnings

import peggy
from .modifiers import predicate, repeat
from .text import char2code, identifier2text, literal2text

IgnoredNode = ['Ws', 'Open', 'Close', 'Alt']


def range2json(ast, data, unit):
	assert (ast['step']['type'] == 'CALL')
	assert (ast['step']['data'] == 'Range')
	if len(ast['children']) == 1:
		unit['data'].append(char2code(ast['children'][0], data))
	elif len(ast['children']) == 2:
		a = char2code(ast['children'][0], data)
		b = char2code(ast['children'][1], data)
		for c in range(a, b + 1):
			unit['data'].append(c)
	else:
		raise RuntimeError()


class IgnoredSyntaxWarning(UserWarning):
	pass


def warn_ignored(ast, data):
	"""
	Warn about what is valid in a grammar but has no equivalent in Peggy.
	"""
	labels = code = False
	todo = [ast]
	while todo:
		node = todo.pop()
		todo.extend(node['children'])
		if node['step']['data'] == 'Code':
			code = True
		elif node['step']['data'] == 'Unit':
			# labels do not have any node
			if re.match('[a-zA-Z0-9_-]+:', peggy.astdata(node, data)):
				labels = True
	for found, message in (
	    (labels, 'Labels are ignored: they are not part of the resulting tree.'),
	    (code, 'Code blocks are ignored: process the resulting tree instead.'),
	):
		if found:
			# report the caller of peggy.grammars.convert()
			warnings.warn(message, IgnoredSyntaxWarning, stacklevel = 4)


def filter_ignored(nodes):
	return filter(
	    lambda ast: not ast['step']['type'] == 'CALL' or ast['step']['data'] not in IgnoredNode,
	    nodes
	)


def filter_node(node):
	node['children'] = list(map(filter_node, filter_ignored(node['children'])))
	return node


def unit2json(ast, data):
	unit = {'ast': 'BUILD'}
	prefixes = []
	suffix = ''
	while ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'Prefix':
		# the node also covers the following whitespaces and comments
		prefixes.append(peggy.astdata(ast['children'][0], data)[0])
		ast['children'].pop(0)

	if ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'Literal':
		unit['type'] = 'STRING'
		unit['data'] = literal2text(ast['children'][0], data)
		unit['ast'] = 'VOID'
	elif ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'CaseLiteral':
		unit['type'] = 'STRING'
		unit['data'] = literal2text(ast['children'][0], data)
		unit['ast'] = 'VOID'
	elif ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'Identifier':
		unit['type'] = 'CALL'
		unit['data'] = identifier2text(ast['children'][0], data)
	elif ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'CharClass':
		unit['type'] = 'RANGE'
		unit['data'] = peggy.Range()
		unit['ast'] = 'VOID'
		for child in ast['children'][0]['children']:
			range2json(child, data, unit)
	elif ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'WildCard':
		unit['type'] = 'WILDCARD'
		unit['ast'] = 'VOID'
	else:
		unit = node2json(ast['children'][0], data)
	ast['children'].pop(0)

	if ast['children'] and ast['children'][0]['step'][
	    'type'] == 'CALL' and ast['children'][0]['step']['data'] == 'Suffix':
		suffix = peggy.astdata(ast['children'][0], data)
		ast['children'].pop(0)

	if suffix:
		if suffix in ('*', '+', '?'):
			unit = repeat(unit, suffix)
		elif suffix == 'i':
			assert (unit['type'] == 'STRING')
			unit['type'] = 'STRINGI'
		else:
			raise NotImplementedError(
			    'suffix {} not implemented'.format(suffix)
			)

	# the closest prefix applies first
	for prefix in reversed(prefixes):
		if prefix in ('&', '!'):
			unit = predicate(unit, prefix)
		elif prefix == '$':
			pass
		else:
			raise NotImplementedError(
			    'prefix {} not implemented'.format(prefix)
			)

	return unit


def sequence2json(ast, data):
	assert (len(ast['children']) > 0)

	if len(ast['children']) == 1:
		return node2json(ast['children'][0], data)

	node = {
	    'type': 'SEQUENCE',
	    'data': [],
	    'ast': "SKIP",
	}
	for child in ast['children']:
		node['data'].append(node2json(child, data))
	return node


def alternation2json(ast, data):
	assert (len(ast['children']) > 0)

	if len(ast['children']) == 1:
		return node2json(ast['children'][0], data)

	a = {
	    'type': 'CHOICE',
	    'data': [],
	    'ast': "SKIP",
	}
	for i in range(0, len(ast['children'])):
		a['data'].append(node2json(ast['children'][i], data))
	return a


def node2json(node, data):
	if node['step']['type'] == 'CALL':
		if node['step']['data'] == 'Alternation':
			return alternation2json(node, data)
		elif node['step']['data'] == 'Sequence':
			return sequence2json(node, data)
		elif node['step']['data'] == 'Unit':
			return unit2json(node, data)
		else:
			raise NotImplementedError(
			    'Unknown rule {}'.format(node['step']['data'])
			)
	raise RuntimeError('Unknown step: {}'.format(node['step']))


def grammar2json(ast, data):
	g = {}
	assert (ast['step']['type'] == 'CALL' and ast['step']['data'] == 'Grammar')
	warn_ignored(ast, data)
	filter_node(ast)
	if ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'Code':
		ast['children'].pop(0)
	for definition in ast['children']:
		assert (definition['step']['type'] == 'CALL')
		assert (definition['step']['data'] == 'Definition')
		identifier = definition['children'][0]
		assert (
		    identifier['step']['type'] == 'CALL'
		    and identifier['step']['data'] == 'Identifier'
		)
		definition['children'].pop(0)
		if definition['children'][0]['step']['type'] == 'CALL' and definition[
		    'children'][0]['step']['data'] == 'CaseLiteral':
			definition['children'].pop(0)
		assert (len(definition['children']) == 1)
		rule = identifier2text(identifier, data)
		g[rule] = {
		    'type': 'RULE',
		    'ast': 'BUILD',
		    'data': node2json(definition['children'][0], data),
		}
	return g
