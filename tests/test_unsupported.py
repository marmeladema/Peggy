import contextlib
import io
import os
import tempfile
import unittest
import warnings

import peggy.convert
import peggy.grammars
from peggy.grammars.pegjs import IgnoredSyntaxWarning


def convert(format, source):
	ast = peggy.grammars.parse(format, source)
	assert not ast['error'] and ast['length'] == len(source)
	return peggy.grammars.convert(format, source, ast)


class TestWaxeye(unittest.TestCase):
	def check(self, source, message):
		with self.subTest(source = source):
			with self.assertRaises(NotImplementedError) as context:
				convert('waxeye', source)
			self.assertEqual(str(context.exception), message)

	def test_labels(self):
		message = 'Labels are not supported: x= at line 1'
		for unit in ("x='a'", "x = 'a'", "*x='a'", "x=*'a'", "'b' ('c' x='a')"):
			self.check('S <- ' + unit, message)
		self.check(
		    "S <- A\n\n# comment\nA <- 'a'\n   | long-name=S",
		    'Labels are not supported: long-name= at line 5'
		)

	def test_actions(self):
		self.check("S <- @act", 'Actions are not supported: @act at line 1')
		self.check(
		    "S <- 'a'\n     @act<b, c>",
		    'Actions are not supported: @act at line 2'
		)


class TestPegjs(unittest.TestCase):
	def check(self, source, expected):
		with self.subTest(source = source):
			with warnings.catch_warnings(record = True) as caught:
				warnings.simplefilter('always')
				parser = convert('pegjs', source)
			self.assertEqual(
			    [str(w.message).split(':')[0] for w in caught], expected
			)
			for warning in caught:
				self.assertIs(warning.category, IgnoredSyntaxWarning)
				self.assertEqual(warning.filename, __file__)
			self.assertEqual(parser.parse('aa', 'S')['length'], 2)

	def test_warnings(self):
		labels, code = 'Labels are ignored', 'Code blocks are ignored'
		self.check("S = 'a' ('a')", [])
		self.check("S = 'a' /* x:'b' { c } */ 'a'", [])
		self.check("S = ('x:' / 'a') [a:{}]", [])
		self.check("S = x:'a' ('b' / y:'a')", [labels])
		self.check("S = x:&'a' 'a'+", [labels])
		self.check("S = 'a' 'a' { return 1 }", [code])
		self.check("{ var x = { y: 1 }; }\nS = 'a' 'a'", [code])
		self.check("S = x:'a'+ { return x }", [labels, code])

	def test_command(self):
		with tempfile.TemporaryDirectory() as tmp:
			path = os.path.join(tmp, 'grammar.pegjs')
			with open(path, 'w', encoding = 'utf-8') as fd:
				fd.write("S = x:'a' { return x }")
			stdout, stderr = io.StringIO(), io.StringIO()
			with contextlib.redirect_stdout(stdout):
				with contextlib.redirect_stderr(stderr):
					peggy.convert.main(['pegjs', path])
		self.assertEqual(
		    [line.split(':')[0:2] for line in stderr.getvalue().splitlines()], [
		        ['Warning', ' Labels are ignored'],
		        ['Warning', ' Code blocks are ignored'],
		    ]
		)
