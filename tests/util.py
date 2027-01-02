import difflib
import sys
import unittest
import tempfile
import json

import peggy
import peggy.analysis
import peggy.chars
import peggy.grammars


def count_lines(func, *args):
	"""
	Number of lines of peggy/analysis.py and peggy/chars.py executed by a call:
	unlike the time it takes, this does not depend on the computer. What is done
	inside functions written in C, such as the union of two sets, is not seen.
	"""
	files = (peggy.analysis.__file__, peggy.chars.__file__)
	count = 0

	def trace_line(frame, event, arg):
		nonlocal count
		count += event == 'line'
		return trace_line

	def trace_call(frame, event, arg):
		if frame.f_code.co_filename in files:
			return trace_line

	previous = sys.gettrace()
	sys.settrace(trace_call)
	try:
		func(*args)
	finally:
		sys.settrace(previous)
	return count


class PeggyTestCase(unittest.TestCase):
	def assertUnifiedDiff(self, fromfile, tofile):
		with open(fromfile, 'rt') as a_fd, open(tofile, 'rt') as b_fd:
			a_lines = a_fd.readlines()
			b_lines = b_fd.readlines()
			self.assertGreater(len(a_lines), 0)
			self.assertGreater(len(b_lines), 0)
			diff = ''.join(
			    difflib.unified_diff(
			        a_lines, b_lines, fromfile = fromfile, tofile = tofile
			    )
			)
			if diff:
				self.fail('\n' + diff)

	def idempotence(self, grammar, data, ref):
		ast = peggy.grammars.parse(grammar, data)

		if ast.error:
			raise RuntimeError(
			    'Could not parse input grammar with {} format'.format(grammar)
			)
		elif ast.length < len(data):
			peggy.astprint(ast.nodes[0], data)
			raise RuntimeError(
			    'Could only parse {} of {} bytes of input grammar with {} format'
			    .format(ast.length, len(data), grammar)
			)

		parser = peggy.grammars.convert(grammar, data, ast)
		with tempfile.NamedTemporaryFile(
		) as src_fd, tempfile.NamedTemporaryFile() as dst_fd:
			src_fd.write(
			    json.dumps(ref, sort_keys = True, indent = 2).encode('utf-8')
			)
			src_fd.flush()
			dst_fd.write(
			    parser.json(sort_keys = True, indent = 2).encode('utf-8')
			)
			dst_fd.flush()
			self.assertUnifiedDiff(src_fd.name, dst_fd.name)
