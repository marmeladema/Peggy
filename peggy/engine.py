"""
Match typed nodes against some input.

Nodes waiting for the result of another one are on a stack rather than being
handled by recursive functions, as the depth of these is limited by Python.
"""
from .nodes import (
    AnyCharacter, Call, CaselessText, Characters, Choice, Mode, Predicate, Repeat,
    Sequence, Text
)
from .tree import Tree

# end of the match of a node which failed
FAILED = -1
# result of a rule which failed
FAILURE = (FAILED, ())


class Frame:
	"""
	A node waiting for the result of one of its children.

	`position` is the end of what was matched so far, and `index` the number of
	children already tried.
	"""
	__slots__ = ('node', 'start', 'position', 'index', 'trees', 'alternatives')

	def __init__(self, node, start):
		self.node = node
		self.start = start
		self.position = start
		self.index = 0
		self.trees = ()


class CallFrame:
	"""
	A call waiting for the result of its rule.

	`void` is the value to restore once it is done, and `again` tells that the
	same call was already done before, without caching it.

	The other attributes are only useful if the rule is left-recursive: its `best`
	result so far, whether it was `used` by the rule itself, and whether the
	result is `dependent` on the one of another rule still being matched.
	"""
	__slots__ = ('node', 'start', 'void', 'again', 'best', 'used', 'dependent')

	def __init__(self, node, start, void):
		self.node = node
		self.start = start
		self.void = void
		self.again = False
		self.best = FAILURE
		self.used = False
		self.dependent = False


def build(mode, rule, start, end, trees):
	"""
	Trees to give to the parent of a node which found some `trees`.
	"""
	if mode is Mode.VOID:
		return ()
	if mode is Mode.SKIP or mode is Mode.PRUNE and len(trees) == 1:
		return trees
	return (Tree(rule, start, end, trees), )


def trace(stack, rule, position, end = None):
	depth = sum(type(frame) is CallFrame for frame in stack)
	if end is None:
		result = ''
	elif end == FAILED:
		result = ': failed'
	else:
		result = ': matched up to {}'.format(end)
	print('{}{} at {}{}'.format('  ' * depth, rule.name, position, result))


def run(rules, rule, text, debug = False):
	"""
	Match a rule at the start of a text.

	Returns the end of the match, the trees found inside, the last position where
	something failed to match, and the number of nodes which were tried.
	"""
	size = len(text)
	stack = []
	# left-recursive calls being matched, and the index of each of them by rule
	# and position
	calls = []
	active = {}
	# Results by position, for each rule which is cached. Their trees are None if
	# they were not created.
	#
	# Few of the rules which can be matched several times at the same position
	# really are. Those which are likely to be are cached from the start. The others
	# are only cached once it happens: `tried` has a bit for each position where
	# they were matched.
	#
	# The latter are thus matched again at most once where they were before being
	# cached. What they call meanwhile is also matched again, but will not be any
	# more: this is not a reason to cache it.
	caches = [{} if other.shared else None for other in rules.values()]
	tried = [None] * len(rules)
	again = False
	furthest = 0
	count = 0

	node = Call(rule, Mode.SKIP)
	position = 0
	# None, unless what is being matched is inside something whose trees are
	# forgotten. Trees are then only created inside some rules, which are those
	# needed after going back.
	void = frozenset() if rule.mode is Mode.VOID else None
	while True:
		# Try to match `node` at `position`. This either sets `end` and `trees`, or
		# continues with one of the children.
		count += 1
		kind = type(node)
		trees = ()
		if (
		    node.first is not None and position < size
		    and not node.first[text[position]]
		):
			end = FAILED
		elif kind is Call:
			rule = node.rule
			cache = caches[rule.index]
			inside = void
			if inside is None and node.mode is Mode.VOID:
				inside = node.kept
			forget = inside is not None
			if forget and rule in inside:
				inside = None
			result = None
			if rule.recursive:
				index = active.get((rule, position))
				if index is not None:
					# Left recursion: use the best result found so far. Whatever is
					# being matched since then depends on it, and must not be cached.
					calls[index].used = True
					for call in calls[index + 1:]:
						call.dependent = True
					result = calls[index].best
				elif cache is not None and not any(
				    (other, position) in active for other in rule.recursive
				):
					# Otherwise, the cached result was found by matching this other
					# rule from scratch, instead of using its best result so far.
					result = cache.get(position)
			elif cache is not None:
				result = cache.get(position)
			incomplete = False
			if result is not None and result[1] is None and not forget:
				# match it again to get the trees
				result = None
				incomplete = True
			if debug:
				trace(stack, rule, position, None if result is None else result[0])
			if result is None:
				frame = CallFrame(node, position, void)
				if rule.shared:
					if incomplete and not again:
						again = frame.again = not rule.recursive
				elif rule.retried:
					bits = tried[rule.index]
					if bits is None:
						bits = tried[rule.index] = bytearray(size // 8 + 1)
					bit = 1 << (position & 7)
					if not bits[position >> 3] & bit:
						bits[position >> 3] |= bit
					elif not again:
						if cache is None:
							caches[rule.index] = {}
						# results which depend on other rules are not cached, so
						# left-recursive ones could be matched many times
						again = frame.again = not rule.recursive
				if rule.recursive:
					active[rule, position] = len(calls)
					calls.append(frame)
				stack.append(frame)
				node = rule.node
				void = inside
				continue
			end, trees = result
			if forget:
				trees = ()
			elif end > position:
				trees = build(node.mode, rule.name, position, end, trees)
		elif kind is Choice:
			alternatives = node.nodes
			if position < size:
				alternatives = node.alternatives[text[position]]
			if len(alternatives) > 1:
				frame = Frame(node, position)
				frame.alternatives = alternatives
				stack.append(frame)
			if alternatives:
				node = alternatives[0]
				continue
			end = FAILED
		elif kind is Sequence:
			stack.append(Frame(node, position))
			node = node.nodes[0]
			continue
		elif kind is Text:
			if text.startswith(node.text, position):
				end = position + len(node.text)
			else:
				end = FAILED
		elif kind is Characters:
			if position < size and node.characters[text[position]]:
				end = position + 1
			else:
				end = FAILED
		elif kind is AnyCharacter:
			end = position + 1 if position < size else FAILED
		elif kind is CaselessText:
			end = position + node.length
			if text[position:end].lower() != node.text:
				end = FAILED
		else:
			# Repeat, Predicate and Build
			stack.append(Frame(node, position))
			node = node.node
			continue
		if end == FAILED and position > furthest:
			furthest = position

		# Give the result to the nodes waiting for it, until one of them needs to
		# try something else.
		while stack:
			frame = stack[-1]
			node = frame.node
			kind = type(node)
			if kind is Call:
				rule = node.rule
				start = frame.start
				cache = caches[rule.index]
				if rule.recursive:
					if end > frame.best[0]:
						frame.best = (end, trees)
						if frame.used:
							# try to find a longer match based on this one
							frame.used = False
							node = rule.node
							position = start
							break
					end, trees = frame.best
					calls.pop()
					del active[rule, start]
					if frame.dependent:
						cache = None
				if cache is not None:
					if end == FAILED:
						cache[start] = FAILURE
					elif void is not None:
						cache.setdefault(start, (end, None))
					else:
						cache[start] = (end, trees)
				if frame.again:
					again = False
				stack.pop()
				if debug:
					trace(stack, rule, start, end)
				void = frame.void
				if void is not None:
					trees = ()
				elif end > start:
					trees = build(node.mode, rule.name, start, end, trees)
			elif kind is Sequence:
				if end == FAILED:
					stack.pop()
					trees = ()
					continue
				if trees:
					frame.trees += trees
				frame.index += 1
				if frame.index < len(node.nodes):
					node = node.nodes[frame.index]
					position = end
					break
				stack.pop()
				trees = frame.trees
			elif kind is Choice:
				frame.index += 1
				if end == FAILED and frame.index < len(frame.alternatives):
					node = frame.alternatives[frame.index]
					position = frame.start
					break
				stack.pop()
			elif kind is Repeat:
				if end > frame.position:
					if trees:
						if not frame.trees:
							frame.trees = []
						frame.trees.extend(trees)
					frame.position = end
					frame.index += 1
					if frame.index < node.max:
						node = node.node
						position = end
						break
				elif end != FAILED:
					# It would be repeated forever without consuming anything: this is
					# enough to reach the minimum.
					frame.index = max(frame.index + 1, node.min)
				stack.pop()
				if frame.index >= node.min:
					end = frame.position
					trees = tuple(frame.trees)
				else:
					end = FAILED
					trees = ()
			elif kind is Predicate:
				stack.pop()
				end = frame.start if (end != FAILED) is node.expected else FAILED
				if end == FAILED and frame.start > furthest:
					furthest = frame.start
				trees = ()
			else:
				stack.pop()
				if end > frame.start and void is None:
					trees = build(node.mode, None, frame.start, end, trees)
			if end == frame.start:
				# trees of what matched nothing are not kept
				trees = ()
		else:
			return end, trees, furthest, count
