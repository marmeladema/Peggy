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


def start_calls(node, nullable):
	"""
	Names of the rules which a node can directly call at its own position.

	Unlike edge_calls(), this includes the calls made by predicates.
	"""
	if node['type'] == 'CALL':
		return {node['data']}
	if node['type'] == 'RULE':
		return start_calls(node['data'], nullable)
	calls = set()
	if node['type'] in ('SEQUENCE', 'CHOICE'):
		for child in node['data']:
			calls |= start_calls(child, nullable)
			if node['type'] == 'SEQUENCE' and not is_nullable(child, nullable):
				break
	return calls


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
	Names of the rules which can be matched several times at the same position,
	and whose results are thus worth to be memoized.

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
