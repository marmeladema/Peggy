import bisect
import functools
import sys


def is_sorted(values):
	# when they are, sorted() only goes through them once, which is faster than
	# comparing them one by one in Python
	return sorted(values) == values


class Range(list):
	"""
	Set of characters, as the first and last ones of each interval.

	Intervals are sorted, and neither overlap nor touch each other. This is not
	checked when creating a Range from a list: if they may not be, the only thing
	to do with it is to give it to extend() on another Range.
	"""

	def __reduce__(self):
		# By default, copy and pickle rebuild lists by appending their items,
		# but append() expects characters and not the bounds of intervals.
		return type(self), (list(self), )

	def copy(self):
		return type(self)(self)

	def append(self, c):
		self.add(c, c)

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
		# Bounds are sorted: find the intervals which overlap or touch the new one,
		# and replace them all. An odd index is the end of an interval.
		first = bisect.bisect_left(self, a - 1)
		first -= first % 2
		last = bisect.bisect_right(self, b + 1)
		last += last % 2
		if first < last:
			a = min(a, self[first])
			b = max(b, self[last - 1])
		self[first:last] = [a, b]

	def difference(self, r):
		"""
		Characters which are not in another Range.
		"""
		result = type(self)()
		for i in range(0, len(self), 2):
			start, end = self[i], self[i + 1]
			# first interval which does not end before this one
			j = bisect.bisect_left(r, start)
			j -= j % 2
			while start <= end and j < len(r) and r[j] <= end:
				if start < r[j]:
					list.extend(result, (start, r[j] - 1))
				start = max(start, r[j + 1] + 1)
				j += 2
			if start <= end:
				list.extend(result, (start, end))
		return result

	def __contains__(self, c):
		assert (len(self) % 2 == 0)
		# first bound which is not before the character
		i = bisect.bisect_left(self, c)
		return i % 2 == 1 or i < len(self) and self[i] == c

	def overlaps(self, r):
		short, long = sorted((self, r), key = len)
		for i in range(0, len(short), 2):
			# first bound which is not before the start of this interval
			j = bisect.bisect_left(long, short[i])
			if j % 2 or j < len(long) and long[j] <= short[i + 1]:
				return True
		return False


class CharacterSet(dict):
	"""
	Whether characters belong to a Range. This is remembered for the most common
	ones, and searched each time for the others to use a limited amount of memory.
	"""
	__slots__ = ('range', )

	def __init__(self, range):
		self.range = Range(range)
		if not is_sorted(self.range):
			# this can happen in a grammar written as JSON
			self.range = Range()
			self.range.extend(Range(range))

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
