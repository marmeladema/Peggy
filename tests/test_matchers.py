import contextlib
import copy
import io
import pickle
import random
import sys
import unittest
import unittest.mock

import peggy
import peggy.grammars
from peggy.analysis import all_calls, components, reachable
from peggy.chars import Range
from peggy.engine import run
from peggy.matchers import MAX_DEPTH
from .test_ecmascript import peg_path
from .test_engine import call, choice, rule, sequence, text

forever = sys.maxsize


def convert(source):
	ast = peggy.grammars.parse('waxeye', source)
	assert ast.length == len(source)
	return peggy.grammars.convert('waxeye', source, ast)


def without_functions(parser):
	"""
	Same parser, with everything done by the engine.
	"""
	result = peggy.Peggy(parser._grammar)
	result._rules = result._engine_rules = result.compile(functions = False)
	return result


def describe(result):
	"""
	Everything in a result but the number of steps.
	"""
	trees = []
	todo = list(result.nodes)
	while todo:
		tree = todo.pop()
		trees.append((tree.rule, tree.start, tree.end, len(tree.children)))
		todo.extend(tree.children)
	return result.error, result.length, result.furthest, trees


def profile(func, *args):
	"""
	Number of calls of Python functions, and how deep they were.
	"""
	count = depth = deepest = 0

	def trace(frame, event, arg):
		nonlocal count, depth, deepest
		if event == 'call':
			count += 1
			depth += 1
			deepest = max(deepest, depth)
		elif event == 'return':
			depth -= 1

	previous = sys.getprofile()
	sys.setprofile(trace)
	try:
		func(*args)
	finally:
		sys.setprofile(previous)
	return count, deepest


class TestMatchers(unittest.TestCase):
	def compare(self, parser, *inputs, name = 'S'):
		engine = without_functions(parser)
		for data in inputs:
			with self.subTest(grammar = parser._grammar, data = data):
				self.assertEqual(
				    describe(parser.parse(data, name)),
				    describe(engine.parse(data, name))
				)

	def test_single_step(self):
		# the call of S, and the function of its rule
		for source, data in (
		    ("S <- '/*' *(!'*/' .) '*/'", '/* a * b */'),
		    ("S <- '#' *(!E .) E\nE <: '\\r\\n' | '\\n' | '\\r'", '# a b\r\n'),
		    ("S <- ['] *('\\\\' . | !['] .) [']", "'a\\'b'"),
		    ("S <- +[0-9] ?('.' *[0-9])", '12.345'),
		):
			with self.subTest(source = source):
				parser = convert(source)
				result = parser.parse(data, 'S')
				self.assertEqual(result.length, len(data))
				self.assertEqual(result.count, 1)
				self.compare(
				    parser, *(data[:i] for i in range(len(data))), data * 2
				)

	def test_recursive_rules(self):
		rules = convert("S <- 'a' S | T\nT <- T 'b' | C\nC <- 'c'").compile()
		self.assertEqual(
		    {name: rules[name].match is not None for name in rules}, {
		        'S': False,
		        'T': False,
		        'C': True,
		    }
		)

	def test_repeat(self):
		for node in (
		    text('a'), text('ab'), sequence(text('a', min = 0), text('b')),
		    text('a', predicate = True),
		    sequence(text('a', predicate = False), {'type': 'WILDCARD', 'ast': 'VOID'}),
		    sequence(text('ab', predicate = False), {'type': 'WILDCARD', 'ast': 'VOID'}),
		    choice(text('a'), text('b', min = 0)),
		):
			for bounds in (
			    (0, forever), (1, forever), (0, 1), (2, 3), (0, 0), (3, 2), (-1, -1)
			):
				minimum, maximum = bounds
				grammar = {
				    'S': rule(
				        sequence(
				            sequence(node, min = minimum, max = maximum),
				            text('b', min = 0)
				        )
				    )
				}
				parser = peggy.Peggy(grammar)
				inputs = ('', 'a', 'b', 'aa', 'aaaab', 'abab', 'bbbb', 'cab', 'ccc')
				self.compare(parser, *inputs)
				parser.compute_lookahead()
				self.compare(parser, *inputs)

	def test_furthest_in_predicate(self):
		# the failure of 'b' is after the start of the function which fails
		self.compare(convert("S <- 'x' | !('a' 'a' ?'b') 'a'"), 'aac', 'ac', 'x')

	def test_furthest_in_cache(self):
		# a failure is noted at the position of a rule once it is cached, even if the
		# rule notes nothing by itself
		for excluded in ("'{{'", "'{'", "('{{' | '{')"):
			parser = convert("S <- *T\nT <- *C\nC <: !{} .".format(excluded))
			self.compare(parser, 'ab{{c', '{{', 'ab', '{', '')

	def test_furthest_without_candidate(self):
		self.compare(convert("S <- 'a' ?('b' 'c' | 'd' 'e')"), 'ax', 'abx', 'a')

	def test_choice_in_predicate(self):
		# 'a' is not enough to know that the excluded part matches
		self.compare(
		    convert("S <- *(!('a' 'b' | 'c') .) C\nC <- *."), 'aaab', 'aac', 'aa'
		)

	def test_written_lookahead(self):
		# it can be more strict than needed: what it tells is always used
		letters = {'type': 'RANGE', 'ast': 'VOID', 'data': [97, 122]}
		strict = [97, 99]
		for node in (
		    sequence(letters, lookahead = strict),
		    {**letters, 'lookahead': strict},
		    sequence(text('dx', min = 0), letters, lookahead = strict),
		    choice({**letters, 'lookahead': strict}, text('0', lookahead = [48, 48])),
		    choice(
		        sequence(text('a'), text('x')),
		        sequence(text('d'), text('e', predicate = False), text('e')),
		        lookahead = strict
		    ),
		):
			for outer in (node, sequence(node, min = 0, max = forever)):
				parser = peggy.Peggy(
				    {'S': rule(sequence(outer, text('x', min = 0)))}
				)
				self.compare(parser, 'ax', 'dx', 'aadx', '0', 'de', 'z', '')

	def test_copy(self):
		parser = convert("S <- +(A | B)\nA <- [a-c]\nB <- '(' *[0-9] ')'")
		expected = describe(parser.parse('ab(12)c', 'S'))
		for other in (
		    copy.copy(parser), copy.deepcopy(parser),
		    pickle.loads(pickle.dumps(parser))
		):
			self.assertEqual(describe(other.parse('ab(12)c', 'S')), expected)

	def test_debug(self):
		# every call is displayed
		grammar = {'S': rule(call('A', ast = 'VOID')), 'A': rule(text('a'))}
		stdout = io.StringIO()
		with contextlib.redirect_stdout(stdout):
			peggy.Peggy(grammar, debug = True).parse('a', 'S')
		self.assertIn('  A at 0: matched up to 1', stdout.getvalue())

	def test_random_grammars(self):
		generator = random.Random(1)
		names = ['S', 'A', 'B', 'C']
		modes = ('BUILD', 'PRUNE', 'SKIP', 'VOID')
		letters = 'ab\r\n'

		def create(called, depth):
			kind = generator.choice(
			    ('text', 'range', 'call', 'any') + ('sequence', 'choice') * depth
			)
			options = {}
			if generator.random() < 0.3:
				options['min'], options['max'] = generator.choice(
				    ((0, 1), (0, forever), (1, forever), (2, 3), (0, 0))
				)
			if generator.random() < 0.15:
				options['predicate'] = generator.random() < 0.4
			if kind == 'text':
				data = ''.join(generator.choices(letters, k = generator.randint(1, 2)))
				return text(data, **options)
			if kind == 'range':
				data = [
				    ord(c) for c in sorted(generator.sample(letters, 2)) for i in '01'
				]
				return {'type': 'RANGE', 'ast': 'VOID', 'data': data, **options}
			if kind == 'any':
				return {'type': 'WILDCARD', 'ast': 'VOID', **options}
			options['ast'] = generator.choice(modes)
			if kind == 'call':
				return call(generator.choice(called), **options)
			nodes = [
			    create(called, depth - 1) for i in range(generator.randint(1, 3))
			]
			return (sequence if kind == 'sequence' else choice)(*nodes, **options)

		functions = 0
		for i in range(150):
			# half of the grammars cannot be recursive
			grammar = {
			    name: rule(
			        create(names if i % 2 else names[j + 1:] + ['Z'], 2),
			        generator.choice(modes)
			    )
			    for j, name in enumerate(names)
			}
			grammar['Z'] = rule(text('a'))
			parser = peggy.Peggy(grammar)
			if i % 3:
				parser.compute_lookahead()
			functions += sum(
			    rule.match is not None for rule in parser.compile().values()
			)
			self.compare(
			    parser, *(
			        ''.join(generator.choices(letters, k = generator.randint(0, 9)))
			        for j in range(8)
			    )
			)
		self.assertGreater(functions, 300)


class TestStack(unittest.TestCase):
	# parse(), run(), and looking for a character in a dictionary
	others = 5

	def check(self, parser, data):
		result = parser.parse(data, 'S')
		self.assertEqual(result.length, len(data))
		count, depth = profile(parser.parse, data, 'S')
		self.assertLessEqual(depth, MAX_DEPTH + self.others)
		self.assertEqual(
		    describe(result),
		    describe(without_functions(parser).parse(data, 'S'))
		)
		return depth

	def test_long_input(self):
		# the depth only depends on the grammar
		parser = convert(
		    "S <- *(W | C | ['] *('\\\\' . | !['] .) ['])\n"
		    "W <: +[ \\n]\nC <: '/*' *(!'*/' .) '*/'"
		)
		data = " /* a */\n'b\\'c'"
		self.assertEqual(
		    self.check(parser, data * 10), self.check(parser, data * 1000)
		)

	def test_recursive_rules(self):
		parser = convert("S <- C\nC <: '(' *(C | !')' .) ')'")
		count = sys.getrecursionlimit() * 2
		self.check(parser, '(' * count + ')' * count)

	def test_long_chain(self):
		# only the end of the chain can be matched by functions
		count = MAX_DEPTH * 3
		for link in ("'a' A{} | 'b'", "!'c' ?A{} *'d'"):
			lines = ["S <- A0"]
			for i in range(count):
				lines.append('A{} <: {}'.format(i, link.format(i + 1)))
			lines.append("A{} <: 'a' 'b'".format(count))
			with self.subTest(link = link):
				parser = convert('\n'.join(lines))
				rules = parser.compile()
				self.assertIsNone(rules['A0'].match)
				self.assertIsNotNone(rules['A{}'.format(count - 1)].match)
				self.check(parser, 'a' * count * link.count("'a'") + 'ab')

	def test_longer_chain(self):
		# neither creating functions nor using them is recursive
		count = sys.getrecursionlimit() + 100
		grammar = {
		    'A{}'.format(i): rule(
		        sequence(call('A{}'.format(i + 1)), text('b', min = 0)), 'VOID'
		    )
		    for i in range(count)
		}
		grammar['A{}'.format(count)] = rule(text('a'))
		self.assertEqual(peggy.Peggy(grammar).parse('ab', 'A0').length, 2)

	def test_deep_caller(self):
		# there is always enough room for functions, or they are not used
		lines = ["A{} <: A{} ?'b' | 'd'".format(i, i + 1) for i in range(8)]
		parser = convert('\n'.join(["S <- *A0"] + lines + ["A8 <: +'a'"]))
		engine = without_functions(parser)
		data = 'aaabdabd'
		expected = describe(parser.parse(data, 'S'))
		used = []

		def spy(rules, *args):
			used.append(rules)
			return run(rules, *args)

		def nest(depth, parser):
			if depth:
				return nest(depth - 1, parser)
			try:
				return parser.parse(data, 'S')
			except RecursionError:
				return None

		limit = sys.getrecursionlimit()
		with unittest.mock.patch('peggy.run', spy):
			fallbacks = failures = 0
			for depth in range(limit - 150, limit):
				try:
					reference = nest(depth, engine)
				except RecursionError:
					# not even enough to call parse()
					break
				used.clear()
				result = nest(depth, parser)
				fallbacks += result is not None and len(used) == 2
				failures += result is None
				self.assertEqual(result is None, reference is None)
				if result is not None:
					self.assertEqual(describe(result), expected)
		self.assertGreater(fallbacks, 0)
		self.assertGreater(failures, 0)

	def test_nested_groups(self):
		# same inside a single rule, whose groups are nested
		for wrap in (
		    lambda node: sequence(node, text('b', min = 0)),
		    lambda node: choice(text('c'), node),
		    lambda node: sequence(node, min = 1, max = 2),
		):
			node = text('ab')
			for i in range(MAX_DEPTH + 10):
				node = wrap(node)
			self.check(peggy.Peggy({'S': rule(node)}), 'ab')

	def test_real_grammars(self):
		# the limit is not reached: only recursive rules, and those calling them, are
		# left to the engine
		parsers = [peggy.grammars.load(name) for name in peggy.grammars.all]
		with open(peg_path, encoding = 'utf-8') as peg_fd:
			parsers.append(convert(peg_fd.read()))
		for parser in parsers:
			grammar = parser._grammar
			calls = {name: all_calls(rule) for name, rule in grammar.items()}
			groups = components(calls)
			recursive = {
			    name for name in calls
			    if len(groups[name]) > 1 or name in calls[name]
			}
			for name, rule in parser.compile().items():
				self.assertEqual(
				    rule.match is None,
				    not recursive.isdisjoint(reachable([name], calls)), name
				)


class TestCache(unittest.TestCase):
	def test_shared(self):
		"""
		Each rule calls the next one twice at the same position: the time is
		exponential unless results are cached by functions too.
		"""
		counts = []
		for count in (6, 12):
			lines = ["S <- A0"]
			for i in range(count):
				lines.append("A{0} <: A{1} 'x' | A{1} 'y'".format(i, i + 1))
			lines.append("A{} <: 'a' 'b'".format(count))
			parser = convert('\n'.join(lines))
			# the whole chain is matched by functions
			self.assertIsNotNone(parser.compile()['S'].match)
			data = 'ab' + 'y' * count
			self.assertEqual(parser.parse(data, 'S').length, len(data))
			counts.append(profile(parser.parse, data, 'S')[0])
		self.assertLess(counts[1], counts[0] * 2.5)

	def test_between_engine_and_functions(self):
		# the engine and a function need the same rule at the same position,
		# whichever comes first and whether trees are needed or not
		for source in (
		    "S <- !(A 'x') A R\nA <- B *' ' B\nB <- 'b'",
		    "S <- &(A 'x') A 'x' | A R\nA <- B *' ' B\nB <- 'b'",
		    "S <- V 'x' | A R\nV <: A\nA <- B *' ' B\nB <- 'b'",
		    "S <- A 'x' | V 'y' | A R\nV <: A\nA <- B *' ' B\nB <- 'b'",
		):
			parser = convert(source + "\nR <- '(' R ')' | 'r'")
			self.assertIn('A', parser._retried)
			engine = without_functions(parser)
			for data in ('b  b((r))', 'b bx', 'b by', 'b', 'bbr'):
				with self.subTest(source = source, data = data):
					self.assertEqual(
					    describe(parser.parse(data, 'S')),
					    describe(engine.parse(data, 'S'))
					)

	def test_nothing_is_kept(self):
		# functions are shared by all the inputs
		parser = convert("S <- A 'x' | A 'y'\nA <: +[a-z] ' '")
		for data, length, furthest in (
		    ('ab y', 4, 3), ('c x', 3, 1), ('ab z', 0, 3), ('c x', 3, 1)
		):
			result = parser.parse(data, 'S')
			self.assertEqual(result.length, length)
			self.assertEqual(result.furthest, furthest)


class TestDifference(unittest.TestCase):
	def test_difference(self):
		for a, b, expected in (
		    ([], [1, 2], []),
		    ([1, 9], [], [1, 9]),
		    ([1, 9], [1, 9], []),
		    ([1, 9], [0, 10], []),
		    ([1, 9], [3, 3, 5, 6], [1, 2, 4, 4, 7, 9]),
		    ([1, 3, 5, 9], [3, 5], [1, 2, 6, 9]),
		    ([1, 3, 5, 9], [0, 1, 9, 12], [2, 3, 5, 8]),
		):
			with self.subTest(a = a, b = b):
				result = Range(a).difference(Range(b))
				self.assertEqual(result, expected)
				self.assertIsInstance(result, Range)


if __name__ == '__main__':
	unittest.main()
