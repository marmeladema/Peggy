import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

import peggy.__main__
import peggy.convert

grammars = os.path.join(os.path.dirname(__file__), 'grammars')
peg_path = os.path.join(grammars, 'calc.peg')
json_path = os.path.join(grammars, 'calc.json')


class TestCli(unittest.TestCase):
	def run_main(self, main, *args):
		stdout = io.StringIO()
		with contextlib.redirect_stdout(stdout):
			main(list(args))
		return stdout.getvalue()

	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.tmp = tmp.name
		with open(json_path, encoding = 'utf-8') as fd:
			self.grammar = json.load(fd)

	def test_convert_stdout(self):
		output = self.run_main(peggy.convert.main, 'waxeye', peg_path)
		self.assertEqual(json.loads(output), self.grammar)

	def test_convert_file(self):
		path = os.path.join(self.tmp, 'out.json')
		output = self.run_main(peggy.convert.main, 'waxeye', peg_path, path)
		self.assertEqual(output, '')
		with open(path, encoding = 'utf-8') as fd:
			self.assertEqual(json.load(fd), self.grammar)

	def test_convert_failure_keeps_output(self):
		bad = os.path.join(self.tmp, 'bad.peg')
		path = os.path.join(self.tmp, 'out.json')
		with open(bad, 'w', encoding = 'utf-8') as fd:
			fd.write('not a grammar')
		with open(path, 'w', encoding = 'utf-8') as fd:
			fd.write('previous')
		with self.assertRaises(RuntimeError):
			self.run_main(peggy.convert.main, 'waxeye', bad, path)
		with open(path, encoding = 'utf-8') as fd:
			self.assertEqual(fd.read(), 'previous')

	def test_parse(self):
		path = os.path.join(self.tmp, 'input.txt')
		with open(path, 'w', encoding = 'utf-8') as fd:
			fd.write('1+2*3')
		output = self.run_main(
		    peggy.__main__.main, json_path, 'Expr', path
		)
		self.assertIn('Expr[0:5]', output)

	def test_parse_status(self):
		for data, status, message in (
		    ('1+2', 0, ''),
		    ('1+b', 1, 'Could only parse 1 of 3 characters of the input: error at '
		     'line 1, column 3\n'),
		    ('b+b', 1, 'Could not parse the input: error at line 1, column 1\n'),
		):
			with self.subTest(data = data):
				process = subprocess.run(
				    [sys.executable, '-m', 'peggy', json_path, 'Expr'],
				    input = data,
				    capture_output = True,
				    encoding = 'utf-8'
				)
				self.assertEqual(process.returncode, status)
				self.assertEqual(process.stderr, message)

	def test_parse_without_node(self):
		peg = os.path.join(self.tmp, 'void.peg')
		path = os.path.join(self.tmp, 'void.json')
		data = os.path.join(self.tmp, 'input.txt')
		with open(peg, 'w', encoding = 'utf-8') as fd:
			fd.write("S <: 'a'")
		self.run_main(peggy.convert.main, 'waxeye', peg, path)
		for text, status in (('a', 0), ('ab', 1)):
			with self.subTest(text = text):
				with open(data, 'w', encoding = 'utf-8') as fd:
					fd.write(text)
				stdout = io.StringIO()
				with (
				    contextlib.redirect_stdout(stdout),
				    contextlib.redirect_stderr(io.StringIO())
				):
					self.assertEqual(
					    peggy.__main__.main([path, 'S', data]), status
					)
				self.assertEqual(len(stdout.getvalue().splitlines()), 1)
