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
