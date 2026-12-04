import os
import sys
import json
import jsonpickle
from subprocess import Popen, PIPE
import ast
import glob
import signal
from contextlib import contextmanager
import traceback
import re

@contextmanager
def timeout(time):
    # Register a function to raise a TimeoutError on the signal.
    signal.signal(signal.SIGALRM, lambda signum, frame: sys.exit(2))
    # Schedule the signal to be sent after ``time``.
    signal.alarm(time)
    yield

DEFAULT_TIMEOUT = 15 * 60
def getTimeout(timeoutString):
    if not timeoutString.isdigit():
        return DEFAULT_TIMEOUT
    return int(timeoutString)

class Result:
    def __init__(self, filename, message, patternId, line, sourceId):
        self.filename = filename
        self.message = message
        self.patternId = patternId
        self.line = line
        self.sourceId = sourceId
    def __str__(self):
        return f'Result({self.filename},{self.message},{self.patternId},{self.line},{self.sourceId})'
    def __repr__(self):
        return self.__str__()
    def __eq__(self, o):
        return self.filename == o.filename and self.message == o.message and self.patternId == o.patternId and self.line == o.line and self.sourceId == o.sourceId

def toJson(obj): return jsonpickle.encode(obj, unpicklable=False, keys=True)

def readJsonFile(path):
    with open(path, 'r') as file:
        res = json.loads(file.read())
    return res


PROSPECTOR_WITH_FILES_FROM_STDIN = (
    "import sys; from prospector.run import main; "
    "sys.argv = ['prospector'] + sys.argv[1:] + sys.stdin.read().splitlines(); main()"
)

def runProspector(options, files, cwd=None):
    process = Popen(
        ['python3', '-c', PROSPECTOR_WITH_FILES_FROM_STDIN] + options,
        stdin=PIPE,
        stdout=PIPE,
        cwd=cwd,
        env={**os.environ, 'NO_COLOR': '1'}
    )
    stdout = process.communicate('\n'.join(files).encode('utf-8'))[0]
    return stdout.decode('utf-8')

def isPython3(f):
    try:
        with open(f, 'r') as stream:
            try:
                ast.parse(stream.read())
            except (ValueError, TypeError, UnicodeError):
                # Assume it's the current interpreter.
                return True
            except SyntaxError:
                # the other version or an actual syntax error on current interpreter
                return False
            else:
                return True
    except Exception:
        # Shouldn't happen, but if it does, just assume there's
        # something inherently wrong with the file.
        return True

def parseResult(json_text):
    messages = json.loads(json_text).get('messages',[])
    denylist_codes = {'failure', "django-not-configured", "import-error", 'D203'}
    def createResults():
        for res in messages:
            if res['code'] not in denylist_codes:
                location = res['location']
                yield Result(
                    filename=location['path'], 
                    message=f"{res['message']} ({res['code']})", patternId=res['source'], line=location['line'] if location['line'] is not None else 1, sourceId=res['code'])
    return list(createResults())

def walkDirectory(directory):
    def generate():
        for filename in glob.iglob(os.path.join(directory, '**/*.py'), recursive=True):
            res = os.path.relpath(filename, directory)
            yield res
    return list(generate())

all_tools = {'pylint', 'pyflakes', 'mccabe', 'dodgy', 'pydocstyle', 'profile-validator','pycodestyle','vulture', 'pyroma', 'mypy','bandit','pyright'}

def readConfiguration(configFile, srcDir):
    def allFiles(): return walkDirectory(srcDir)
    try:
        configuration = readJsonFile(configFile)
        files = configuration.get('files') or allFiles()
        tools = [t for t in configuration['tools'] if t['name'] == 'prospector']
        if tools and tools[0].get('patterns'): 
            prospector = tools[0]
            tools = set([p['patternId'] for p in prospector.get('patterns') or []])
            tools_to_disable = all_tools.difference(tools)
            tools_to_enable = all_tools.intersection(tools)
            options = [f"--without-tool={t}" for t in tools_to_disable] + [f"--with-tool={t}" for t in tools_to_enable] 
        else:
            options = []
            
    except Exception:
        files = allFiles()
        options = []
    return (options, [f for f in files if isPython3(f)])

def runProspectorWith(options, files, cwd):
    res = runProspector(
        ['--output-format=json'] + options,
        files,
        cwd)
    return parseResult(res)

def runTool(configFile, srcDir):
    (options, files) = readConfiguration(configFile, srcDir)
    if not files:
        return []
    filesWithPath = [os.path.join(srcDir,f) for f in files]
    res = runProspectorWith(options, filesWithPath, srcDir)
    for result in res:
        if result.filename.startswith(srcDir):
            result.filename = os.path.relpath(result.filename, srcDir)
    return res

def resultsToJson(results):
    return os.linesep.join([toJson(res) for res in results])

if __name__ == '__main__':
    with timeout(getTimeout(os.environ.get('TIMEOUT_SECONDS') or '')):
        try:
            results = runTool('/.codacyrc', '/src')
            print(resultsToJson(results))
        except Exception:
            traceback.print_exc()
            sys.exit(1)