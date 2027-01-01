import functools
import sys


class Range(list):
	def __reduce__(self):
		# By default, copy and pickle rebuild lists by appending their items,
		# but append() expects characters and not the bounds of intervals.
		return type(self), (list(self), )

	def copy(self):
		return type(self)(self)

	def append(self, c):
		assert (len(self) % 2 == 0)
		for i in range(0, len(self), 2):
			if c < self[i] - 1:
				self.insert(i, c)
				self.insert(i, c)
				return
			elif self[i] - 1 == c:
				self[i] -= 1
				return
			if self[i] <= c and c <= self[i + 1]:
				return
			elif self[i + 1] + 1 == c:
				if i + 2 < len(self) and c == self[i + 2] - 1:
					self.pop(i + 1)
					self.pop(i + 1)
				else:
					self[i + 1] += 1
				return
		super().append(c)
		super().append(c)

	def extend(self, r):
		assert (len(self) % 2 == 0)
		if isinstance(r, Range):
			assert (len(r) % 2 == 0)
			for i in range(0, len(r), 2):
				self.add(r[i], r[i+1])
		else:
			for c in r:
				self.append(c)

	def add(self, a, b):
		assert (len(self) % 2 == 0)
		assert(a <= b)
		for i in range(0, len(self), 2):
			if a <= self[i+1]+1 and b >= self[i]-1:
				a = self[i] = min(a, self[i])
				b = self[i+1] = max(b, self[i+1])
				i += 2
				while i < len(self) and a <= self[i+1]+1 and b >= self[i]-1:
					a = self[i-2] = min(a, self.pop(i))
					b = self[i-1] = max(b, self.pop(i))
				return
			elif b < self[i]:
				super().insert(i, b)
				super().insert(i, a)
				return
		super().extend([a, b])

	def __contains__(self, c):
		assert (len(self) % 2 == 0)
		for i in range(0, len(self), 2):
			if c >= self[i] and c <= self[i + 1]:
				return True
		return False

	def overlaps(self, r):
		return any(
		    self[i] <= r[j + 1] and r[j] <= self[i + 1]
		    for i in range(0, len(self), 2) for j in range(0, len(r), 2)
		)


class CharacterSet(dict):
	"""
	Whether characters belong to a Range. This is remembered for the most common
	ones, and searched each time for the others to use a limited amount of memory.
	"""
	__slots__ = ('range', )

	def __init__(self, range):
		self.range = Range(range)

	def __missing__(self, c):
		found = ord(c) in self.range
		if c <= '\xff':
			self[c] = found
		return found


@functools.cache
def case_table():
	"""
	Map lowercase characters to the other ones which are lowered to a string
	starting with them.
	"""
	table = {}
	for c in map(chr, range(sys.maxunicode + 1)):
		lower = c.lower()
		if lower != c:
			table.setdefault(lower[0], []).append(ord(c))
	return table


def case_variants(c):
	"""
	Characters which can start a string equal to `c` once both are lowered.
	"""
	c = c.lower()[0]
	if c.isascii():
		# avoid to build the whole table for the most common case: besides
		# ASCII, only KELVIN SIGN and LATIN CAPITAL LETTER I WITH DOT ABOVE
		# are lowered to an ASCII letter
		others = {'k': ['\u212a'], 'i': ['\u0130']}.get(c, [])
		return sorted({ord(v) for v in [c, c.upper()] + others})
	return [ord(c)] + case_table().get(c, [])
