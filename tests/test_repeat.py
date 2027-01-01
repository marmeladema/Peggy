import unittest

import peggy.grammars


class TestRepeat(unittest.TestCase):
	def parse(self, source, data, format = 'waxeye'):
		ast = peggy.grammars.parse(format, source)
		self.assertFalse(ast['error'])
		self.assertEqual(ast['length'], len(source))
		return peggy.grammars.convert(format, source, ast).parse(data, 'S')

	def check(self, source, data, length, format = 'waxeye'):
		"""
		Check the length matched by rule S, or None if it must fail.
		"""
		with self.subTest(source = source, data = data):
			ast = self.parse(source, data, format)
			self.assertEqual(ast['error'], length is None)
			if length is not None:
				self.assertEqual(ast['length'], length)

	def children(self, source, data):
		ast = self.parse(source, data)
		self.assertFalse(ast['error'])
		return [
		    data[child['position']:child['position'] + child['length']]
		    for child in ast['nodes'][0]['children']
		]

	def test_empty_iteration(self):
		self.check("S <- *(?'a' ?'c') 'b'", 'b', 1)
		self.check("S <- *(?'a' ?'c') 'b'", 'acaab', 5)
		self.check("S <- +(?'a' ?'c') 'b'", 'b', 1)
		self.check("S <- +(?'a' ?'c') 'b'", 'd', None)
		self.check("S <- *A 'b'\nA <- *'a'", 'aab', 3)
		self.check("S <- *(&'a')", 'a', 0)

	def test_empty_iteration_has_no_node(self):
		self.assertEqual(self.children("S <- *A 'b'\nA <- ?'a'", 'aab'), ['a', 'a'])

	def test_nested_repetitions(self):
		self.check("S <- +(?'a') 'b'", 'b', 1)
		self.check("S <- +(?'a') 'b'", 'aab', 3)
		self.check("S <- ?(+'a') 'b'", 'aab', 3)
		self.check("S <- ?(+'a') 'b'", 'b', 1)

	def test_repeated_predicate(self):
		self.check("S <- ?(!'a') 'a'", 'a', 1)
		self.check("S <- *(!'a') .", 'b', 1)

	def test_nested_predicates(self):
		self.check("S <- !(!'a') .", 'a', 1)
		self.check("S <- !(!'a') .", 'b', None)
		self.check("S <- !(*'a')", 'b', None)
		self.check("S <- &(?'a') .", 'b', 1)

	def test_pegjs(self):
		self.check("S = ('a'?)+ 'b'", 'aab', 3, 'pegjs')
		self.check("S = ('a'?)+ 'b'", 'b', 1, 'pegjs')
		self.check("S = ('a'? 'c'?)* 'b'", 'acb', 3, 'pegjs')
		self.check("S = !(!'a') .", 'a', 1, 'pegjs')
		# a suffix binds tighter than a prefix
		self.check("S = !'a'+ .", 'b', 1, 'pegjs')
		self.check("S = !'a'+ .", 'a', None, 'pegjs')
		self.check("S = (!'a')? 'a'", 'a', 1, 'pegjs')

	def test_combined_prefixes(self):
		self.check("S <- *:'a' 'b'", 'aab', 3)
		self.check("S <- ?!'a' 'a'", 'a', 1)
		self.check("S <- !&'a' .", 'b', 1)
		self.check("S <- !&'a' .", 'a', None)
		self.check("S <- !!'a' .", 'a', 1)
		self.check("S = !&'a' .", 'b', 1, 'pegjs')
		self.check("S = !&'a' .", 'a', None, 'pegjs')
		self.check("S = !$'a'+ .", 'b', 1, 'pegjs')
		self.assertEqual(self.children("S <- *A\nA <- 'a'", 'aa'), ['a', 'a'])
		self.assertEqual(self.children("S <- *:A\nA <- 'a'", 'aa'), [])
		self.assertEqual(self.children("S <- :*A\nA <- 'a'", 'aa'), [])

	def test_space_after_prefix(self):
		self.check("S <- * 'a'", 'aa', 2)
		self.check("S <- * : 'a'", 'aa', 2)
		self.check("S <- ! # note\n 'a' .", 'b', 1)

	def test_incomplete_iteration_is_dropped(self):
		source = "S <- *(Item ',') Item\nItem <- [0-9]"
		self.assertEqual(self.children(source, '1,2,3'), ['1', '2', '3'])
		source = "S <- *(Item ',')\nItem <- [0-9]"
		self.assertEqual(self.children(source, '1,2'), ['1'])
