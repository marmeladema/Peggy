import peggy
from .modifiers import predicate, repeat
from .text import char2code, identifier2text, literal2text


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


def refuse(ast, data, kind, name):
	line = data.count('\n', 0, ast['position']) + 1
	raise NotImplementedError(
	    '{} are not supported: {} at line {}'.format(kind, name, line)
	)


def unit2json(ast, data):
	unit = {'ast': 'BUILD'}
	prefixes = []
	while ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'Prefix':
		# the node also covers the following whitespaces and comments
		prefixes.append(peggy.astdata(ast['children'][0], data)[0])
		ast['children'].pop(0)

	child = ast['children'][0]
	if child['step']['data'] == 'Label':
		refuse(child, data, 'Labels', identifier2text(child, data) + '=')
	if child['step']['data'] == 'Action':
		name = identifier2text(child['children'][0], data)
		refuse(child, data, 'Actions', '@' + name)

	if ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'Literal':
		unit['type'] = 'STRING'
		unit['data'] = literal2text(ast['children'][0], data)
		unit['ast'] = 'VOID'
	elif ast['children'][0]['step']['type'] == 'CALL' and ast['children'][0][
	    'step']['data'] == 'CaseLiteral':
		unit['type'] = 'STRINGI'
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
	for definition in ast['children']:
		assert (definition['step']['type'] == 'CALL')
		assert (definition['step']['data'] == 'Definition')
		assert (len(definition['children']) == 3)
		identifier = definition['children'][0]
		assert (
		    identifier['step']['type'] == 'CALL'
		    and identifier['step']['data'] == 'Identifier'
		)
		arrow = definition['children'][1]
		#print(peggy.astdata(identifier,data),peggy.astdata(arrow,data))
		assert (arrow['step']['type'] == 'CALL')
		rule = identifier2text(identifier, data)
		g[rule] = {
		    'type': 'RULE',
		    'ast': {
		        'LeftArrow': 'BUILD',
		        'VoidArrow': 'VOID',
		        'PruneArrow': 'PRUNE',
		    }[arrow['step']['data']],
		    'data': node2json(definition['children'][2], data),
		}
	return g
