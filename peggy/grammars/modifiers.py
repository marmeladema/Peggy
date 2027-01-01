import sys


def group(unit):
	return {
	    'type': 'SEQUENCE',
	    'data': [unit],
	    'ast': 'SKIP',
	}


def repeat(unit, modifier):
	"""
	Apply one of the '*', '+' and '?' modifiers to a node.
	"""
	# A node only holds a single repetition, and its predicate applies to the
	# result of that repetition: do not override those of a nested node.
	if 'min' in unit or 'max' in unit or 'predicate' in unit:
		unit = group(unit)
	unit['min'] = 1 if modifier == '+' else 0
	unit['max'] = 1 if modifier == '?' else sys.maxsize
	return unit


def predicate(unit, modifier):
	"""
	Apply one of the '&' and '!' modifiers to a node.
	"""
	if 'predicate' in unit:
		unit = group(unit)
	unit['predicate'] = modifier == '&'
	unit['ast'] = 'VOID'
	return unit
