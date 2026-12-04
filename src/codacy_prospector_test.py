from codacy_prospector import *
from codacy_prospector import runProspectorWith
import os
import unittest
import tempfile

def withConfigAndSources(config, sources):
    with tempfile.TemporaryDirectory() as directory:
        codacyrcPath = directory + "/.codacyrc"
        with open(codacyrcPath, "w") as codacyrc:
            print(config, file=codacyrc)
        for (name, source) in sources:
            with open(directory + '/' + name, 'w') as f:
                print(source, file=f)
        return runTool(codacyrcPath, directory)

def python3_file():
    source ='''
##Patterns: E0102

class Test():
    def dup(self):
        return 1

    ##Err: E0102
    def dup(self):
        return 2

##Err: E0102
class Test():
    def __init__(self):
        return

def dup_function():
    return 1

##Err: E0102
def dup_function():
    return 2
'''
    sources = [('E0102.py', source)]
    config = '{"tools":[{"name":"prospector"}],"files":["E0102.py"]}'
    return config, sources

class ResultTest(unittest.TestCase):
    def test_toJson(self):
        result = Result("file.py", "message", "id", 80, "E0102")
        res = toJson(result)
        expected = '{"filename": "file.py", "message": "message", "patternId": "id", "line": 80, "sourceId": "E0102"}'
        self.assertEqual(res, expected)

class ProspectorTest(unittest.TestCase):
    maxDiff = None
    def test_file_list_longer_than_arg_max(self):
        with tempfile.TemporaryDirectory() as directory:
            nested = os.path.join(directory, *(['d' * 50] * 4))
            os.makedirs(nested)
            path = os.path.join(nested, 'unused.py')
            with open(path, 'w', encoding='utf-8') as f:
                print('import os', file=f)
            files = [path] * (8 * 1024 * 1024 // len(path))
            result = runProspectorWith(['--with-tool=pyflakes'], files, directory)
            self.assertIn('unused-import', {r.sourceId for r in result})

    def test_readConfiguration(self):
        with tempfile.TemporaryDirectory() as directory:
            codacyrcPath = os.path.join(directory, ".codacyrc")
            with open(codacyrcPath, "w") as codacyrc:
                print('{"tools":[{"name":"prospector", "patterns":[{"patternId":"pyroma"}]}],"files":["C0111.py"]}', file=codacyrc)
            
            expectedOptions = {'--without-tool=pylint',
                               '--without-tool=pydocstyle',
                               '--without-tool=pycodestyle',
                               '--without-tool=dodgy',
                               '--without-tool=mccabe',
                               '--without-tool=pyflakes',
                               '--without-tool=profile-validator',
                               '--without-tool=vulture',
                               '--without-tool=mypy',
                               '--without-tool=bandit',
                               '--without-tool=pyright',
                               '--without-tool=profile-validator',
                               '--with-tool=pyroma'}
            expectedFiles = ['C0111.py']
            
            (options, files) = readConfiguration(codacyrcPath, "docs/test")
            self.assertEqual(expectedOptions, set(options))
            self.assertEqual(expectedFiles, files)

    def test_python3_file(self):
        (config, sources) = python3_file()
        result = withConfigAndSources(config, sources)
        self.assertEqual(len(result), 4)

    def test_no_conf(self):
        (_, sources) = python3_file()
        result = withConfigAndSources(None, sources)
        self.assertEqual(len(result), 4)

    def test_mypy(self):
        sources = [('typed.py', 'x: int = "s"')]
        config = '{"tools":[{"name":"prospector","patterns":[{"patternId":"mypy"}]}],"files":["typed.py"]}'
        result = withConfigAndSources(config, sources)
        self.assertEqual([(r.patternId, r.sourceId, r.line) for r in result], [('mypy', 'assignment', 1)])

    def test_timeout(self):
        self.assertEqual(getTimeout("60"), 60)
        self.assertEqual(getTimeout("blabla"), DEFAULT_TIMEOUT)

if __name__ == '__main__':
    unittest.main()
