import json
import unittest

import peggy
import peggy.grammars


class TestRules(unittest.TestCase):
	def convert(self, format, source):
		ast = peggy.grammars.parse(format, source)
		self.assertFalse(ast['error'])
		self.assertEqual(ast['length'], len(source))
		return peggy.grammars.convert(format, source, ast)

	def test_names(self):
		for name in ('R9', 'a-b', '_a', 'A0_z-9'):
			for format, arrow in (('waxeye', '<-'), ('pegjs', '=')):
				with self.subTest(name = name, format = format):
					source = "S {0} {1}\n{1} {0} 'x'\n".format(arrow, name)
					parser = self.convert(format, source)
					self.assertEqual(parser.parse('x', 'S')['length'], 1)

	def test_undefined(self):
		source = "S <- B *(!A .) | S\nC <- D 'x'\n"
		with self.assertRaisesRegex(ValueError, '^Undefined rules: A, B, D$'):
			self.convert('waxeye', source)

	def test_undefined_in_json(self):
		grammar = json.loads(self.convert('waxeye', "S <- A\nA <- 'a'").json())
		del grammar['A']
		with self.assertRaisesRegex(ValueError, '^Undefined rules: A$'):
			peggy.Peggy(grammar)

	def test_undefined_start(self):
		parser = self.convert('waxeye', "S <- 'a'")
		with self.assertRaisesRegex(ValueError, '^Undefined rule: T$'):
			parser.parse('a', 'T')

	def test_walk(self):
		types = []
		source = "S <- 'a' | \"b\" . | [c] S"
		self.convert('waxeye', source).walk(
		    lambda node: types.append(node['type'])
		)
		self.assertEqual(
		    types, [
		        'STRING', 'STRINGI', 'WILDCARD', 'SEQUENCE', 'RANGE', 'CALL',
		        'SEQUENCE', 'CHOICE', 'RULE'
		    ]
		)
