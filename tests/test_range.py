import copy
import pickle
import random

import peggy
from peggy.chars import case_table, case_variants
from . import util


class TestRange(util.PeggyTestCase):
	def test_append(self):
		r = peggy.Range([6, 7])
		r.append(1)
		self.assertEqual(r, [1, 1, 6, 7])
		r.append(2)
		self.assertEqual(r, [1, 2, 6, 7])
		r.append(5)
		self.assertEqual(r, [1, 2, 5, 7])

	def test_extend(self):
		r = peggy.Range([6, 7])
		r.extend(peggy.Range([0, 1, 3, 5, 9, 0xFFFF]))
		self.assertEqual(r, [0, 1, 3, 7, 9, 0xFFFF])
		r.extend(peggy.Range([0, 0x10000]))
		self.assertEqual(r, [0, 0x10000])

	def test_add(self):
		r = peggy.Range([6, 7])
		self.assertEqual(r, [6, 7])
		r.add(0, 1)
		self.assertEqual(r, [0, 1, 6, 7])
		r.add(3, 4)
		self.assertEqual(r, [0, 1, 3, 4, 6, 7])
		r.add(2, 2)
		self.assertEqual(r, [0, 4, 6, 7])
		r.add(5, 5)
		self.assertEqual(r, [0, 7])
		r.add(9, 10)
		self.assertEqual(r, [0, 7, 9, 10])
		r.add(0, 0x10000)
		self.assertEqual(r, [0, 0x10000])

	def test_contains(self):
		r = peggy.Range()
		r.add(1, 3)
		r.add(5, 7)
		self.assertNotIn(0, r)
		self.assertIn(1, r)
		self.assertIn(2, r)
		self.assertIn(3, r)
		self.assertNotIn(4, r)
		self.assertIn(5, r)
		self.assertIn(6, r)
		self.assertIn(7, r)
		self.assertNotIn(8, r)

	def test_contains_is_fast(self):
		# this is done while parsing, for each character which is not common
		counts = []
		for count in (40, 80):
			r = peggy.Range()
			for i in range(count):
				r.append(i * 2)
			self.assertIn(r[-1], r)
			counts.append(util.count_lines(r.__contains__, r[-1]))
		self.assertGreater(counts[0], 0)
		self.assertEqual(counts[0], counts[1])

	def test_copy(self):
		copies = {
		    'copy.copy': copy.copy,
		    'copy.deepcopy': copy.deepcopy,
		    'copy method': lambda r: r.copy(),
		}
		for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
			copies['pickle {}'.format(protocol)] = (
			    lambda r, protocol = protocol:
			    pickle.loads(pickle.dumps(r, protocol))
			)
		for name, func in copies.items():
			for data in ([], [48, 57], [1, 1, 3, 7, 9, 0xFFFF]):
				with self.subTest(name = name, data = data):
					r = peggy.Range(data)
					c = func(r)
					self.assertIs(type(c), peggy.Range)
					self.assertEqual(c, data)
					# the copy is independent
					c.add(0x10000, 0x10001)
					self.assertEqual(r, data)

	def test_overlaps(self):
		r = peggy.Range([3, 5, 9, 9])
		for other, expected in (
		    ([], False), ([1, 2], False), ([6, 8, 10, 12], False),
		    ([1, 3], True), ([5, 6], True), ([4, 4], True), ([0, 20], True),
		    ([0, 1, 9, 9], True)
		):
			with self.subTest(other = other):
				self.assertEqual(r.overlaps(peggy.Range(other)), expected)
				self.assertEqual(peggy.Range(other).overlaps(r), expected)

	def test_random(self):
		"""
		Compare with sets of integers, which are much simpler.
		"""
		rng = random.Random(0)

		def interval():
			a = rng.randrange(40)
			return a, a + rng.choice((0, 0, 1, 2, 8))

		def create():
			r, chars = peggy.Range(), set()
			for _ in range(rng.randrange(12)):
				a, b = interval()
				r.add(a, b)
				chars.update(range(a, b + 1))
			return r, chars

		def intervals(chars):
			result = []
			for c in sorted(chars):
				if result and result[-1] == c - 1:
					result[-1] = c
				else:
					result += [c, c]
			return result

		for _ in range(1000):
			r, chars = create()
			other, other_chars = create()
			self.assertEqual(r, intervals(chars))
			self.assertEqual({c for c in range(-1, 60) if c in r}, chars)
			self.assertEqual(r.overlaps(other), not chars.isdisjoint(other_chars))
			c, _ = interval()
			r.append(c)
			chars.add(c)
			self.assertEqual(r, intervals(chars))
			r.extend(other)
			self.assertEqual(r, intervals(chars | other_chars))


class TestCaseVariants(util.PeggyTestCase):
	def test_ascii(self):
		# the shortcut used for ASCII must agree with the complete table
		for c in map(chr, range(128)):
			with self.subTest(c = c):
				lower = c.lower()
				expected = {ord(lower), *case_table().get(lower, [])}
				self.assertEqual(set(case_variants(c)), expected)
