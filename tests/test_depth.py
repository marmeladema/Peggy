import contextlib
import io
import json
import sys
import unittest

import peggy
import peggy.grammars

# deeper than what recursive functions could handle
depth = sys.getrecursionlimit() * 4


class TestDepth(unittest.TestCase):
	def check(self, source, data):
		with self.subTest(source = source):
			ast = peggy.grammars.parse('waxeye', source)
			parser = peggy.grammars.convert('waxeye', source, ast)
			ast = parser.parse(data, 'S')
			self.assertFalse(ast['error'])
			self.assertEqual(ast['length'], len(data))

	def test_parse(self):
		self.check("S <- 'a' S | 'a'", 'a' * depth * 3)
		self.check("S <- '(' S ')' | 'x'", '(' * depth + 'x' + ')' * depth)
		self.check("S <- S 'a' | '(' S ')' | 'x'", '(' * depth + 'x' + ')' * depth)

	def test_recursion_always_ends(self):
		# without consuming anything, rules cannot be called forever
		for source in (
		    "S <- S",
		    "S <- A\nA <- S | A",
		    "S <- ?'x' S 'a' | 'b'",
		    "S <- A S | 'b'\nA <- *'x'",
		    "S <- !S 'a' | 'b'",
		    "S <- *(?S ?A)\nA <- ?S 'b'",
		):
			with self.subTest(source = source):
				ast = peggy.grammars.parse('waxeye', source)
				parser = peggy.grammars.convert('waxeye', source, ast)
				parser.parse('bab', 'S')
				self.assertLess(parser._count, 100)

	def test_json(self):
		data = '[{"a":' * (depth // 2) + '1' + '}]' * (depth // 2)
		ast = peggy.grammars.parse('json', data)
		self.assertEqual(ast['length'], len(data))
		value = peggy.grammars.all['json']['convert'](ast['nodes'][0], data)
		for i in range(depth // 2):
			self.assertEqual(len(value), 1)
			value = value[0]
			self.assertEqual(list(value), ['a'])
			value = value['a']
		self.assertEqual(value, 1)


class TestTree(unittest.TestCase):
	def parse(self, data):
		ast = peggy.grammars.parse('json', data)
		self.assertEqual(ast['length'], len(data))
		return ast['nodes'][0]

	def test_json_order(self):
		data = '{"b": [1, [2, {"d": []}], 3], "a": {"z": 1, "y": {}}, "b2": "", "a": 2}'
		value = peggy.grammars.all['json']['convert'](self.parse(data), data)
		# dictionaries are equal whatever their order is
		self.assertEqual(json.dumps(value), json.dumps(json.loads(data)))

	def test_print(self):
		data = '[1, [2, 3], 4]'
		stdout = io.StringIO()
		with contextlib.redirect_stdout(stdout):
			peggy.astprint(self.parse(data), data)
		self.assertEqual(
		    stdout.getvalue().splitlines(), [
		        "CALL:Json[0:14]",
		        "+--CALL:Array[0:14]",
		        "   +--CALL:Number[1:2]<'1'>",
		        "   +--CALL:Array[4:10]",
		        "      +--CALL:Number[5:6]<'2'>",
		        "      +--CALL:Number[8:9]<'3'>",
		        "   +--CALL:Number[12:13]<'4'>",
		    ]
		)

	def test_print_deep(self):
		count = sys.getrecursionlimit() * 2
		data = '[' * count + ']' * count
		ast = self.parse(data)
		lines = []

		class Output(io.StringIO):
			def write(self, text):
				if text != '\n':
					lines.append(len(text) - len(text.lstrip()))

		with contextlib.redirect_stdout(Output()):
			peggy.astprint(ast, data)
		self.assertEqual(lines, [0] + [3 * i for i in range(count)])
