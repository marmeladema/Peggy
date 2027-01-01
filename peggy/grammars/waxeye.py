import peggy
from .modifiers import predicate, repeat
from .text import char2code, identifier2text, literal2text, split_prefixes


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


def refuse(ast, data, kind, name):
	line = data.count('\n', 0, ast.start) + 1
	raise NotImplementedError(
	    '{} are not supported: {} at line {}'.format(kind, name, line)
	)


def unit2json(ast, data):
	unit = {'ast': 'BUILD'}
	prefixes, (child, *_) = split_prefixes(ast.children, data)

	if child.rule == 'Label':
		refuse(child, data, 'Labels', identifier2text(child, data) + '=')
	elif child.rule == 'Action':
		name = identifier2text(child.children[0], data)
		refuse(child, data, 'Actions', '@' + name)
	elif child.rule == 'Literal':
		unit['type'] = 'STRING'
		unit['data'] = literal2text(child.children, data)
		unit['ast'] = 'VOID'
	elif child.rule == 'CaseLiteral':
		unit['type'] = 'STRINGI'
		unit['data'] = literal2text(child.children, data)
		unit['ast'] = 'VOID'
	elif child.rule == 'Identifier':
		unit['type'] = 'CALL'
		unit['data'] = identifier2text(child, data)
	elif child.rule == 'CharClass':
		unit['type'] = 'RANGE'
		unit['data'] = peggy.Range()
		unit['ast'] = 'VOID'
		for item in child.children:
			range2json(item, data, unit)
	elif child.rule == 'WildCard':
		unit['type'] = 'WILDCARD'
		unit['ast'] = 'VOID'
	else:
		unit = node2json(child, data)

	# the closest prefix applies first
	for prefix in reversed(prefixes):
		if prefix in ('*', '+', '?'):
			unit = repeat(unit, prefix)
		elif prefix in ('&', '!'):
			unit = predicate(unit, prefix)
		elif prefix == ':':
			unit['ast'] = 'VOID'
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
	nodes = [node2json(child, data) for child in ast.children]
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
	for definition in ast.children:
		assert (definition.rule == 'Definition')
		identifier, arrow, alternation = definition.children
		assert (identifier.rule == 'Identifier')
		rule = identifier2text(identifier, data)
		g[rule] = {
		    'type': 'RULE',
		    'ast': {
		        'LeftArrow': 'BUILD',
		        'VoidArrow': 'VOID',
		        'PruneArrow': 'PRUNE',
		    }[arrow.rule],
		    'data': node2json(alternation, data),
		}
	return g
