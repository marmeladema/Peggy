import re
import warnings

import peggy
from .modifiers import predicate, repeat
from .text import char2code, identifier2text, literal2text, split_prefixes

IgnoredNode = ['Ws', 'Open', 'Close', 'Alt']


def range2json(ast, data, unit):
	assert (ast.rule == 'Range')
	if len(ast.children) == 1:
		unit['data'].append(char2code(ast.children[0], data))
	elif len(ast.children) == 2:
		a = char2code(ast.children[0], data)
		b = char2code(ast.children[1], data)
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
		todo.extend(node.children)
		if node.rule == 'Code':
			code = True
		elif node.rule == 'Unit':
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


def children(ast):
	return [child for child in ast.children if child.rule not in IgnoredNode]


def unit2json(ast, data):
	unit = {'ast': 'BUILD'}
	prefixes, (child, *others) = split_prefixes(children(ast), data)
	suffix = ''
	if others and others[0].rule == 'Suffix':
		suffix = peggy.astdata(others[0], data)

	if child.rule in ('Literal', 'CaseLiteral'):
		unit['type'] = 'STRING'
		unit['data'] = literal2text(children(child), data)
		unit['ast'] = 'VOID'
	elif child.rule == 'Identifier':
		unit['type'] = 'CALL'
		unit['data'] = identifier2text(child, data)
	elif child.rule == 'CharClass':
		unit['type'] = 'RANGE'
		unit['data'] = peggy.Range()
		unit['ast'] = 'VOID'
		for item in children(child):
			range2json(item, data, unit)
	elif child.rule == 'WildCard':
		unit['type'] = 'WILDCARD'
		unit['ast'] = 'VOID'
	else:
		unit = node2json(child, data)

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
	return group2json('SEQUENCE', ast, data)


def alternation2json(ast, data):
	return group2json('CHOICE', ast, data)


def group2json(kind, ast, data):
	nodes = [node2json(child, data) for child in children(ast)]
	assert (len(nodes) > 0)
	if len(nodes) == 1:
		return nodes[0]
	return {
	    'type': kind,
	    'data': nodes,
	    'ast': 'SKIP',
	}


def node2json(node, data):
	if node.rule == 'Alternation':
		return alternation2json(node, data)
	elif node.rule == 'Sequence':
		return sequence2json(node, data)
	elif node.rule == 'Unit':
		return unit2json(node, data)
	else:
		raise NotImplementedError('Unknown rule {}'.format(node.rule))


def grammar2json(ast, data):
	g = {}
	assert (ast.rule == 'Grammar')
	warn_ignored(ast, data)
	for definition in children(ast):
		if definition.rule == 'Code':
			continue
		assert (definition.rule == 'Definition')
		# there can be a display name in between
		identifier, *_, alternation = children(definition)
		assert (identifier.rule == 'Identifier')
		rule = identifier2text(identifier, data)
		g[rule] = {
		    'type': 'RULE',
		    'ast': 'BUILD',
		    'data': node2json(alternation, data),
		}
	return g
