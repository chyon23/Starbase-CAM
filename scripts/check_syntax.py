import py_compile, sys
try:
    py_compile.compile(sys.argv[1], doraise=True)
    print("Syntax OK:", sys.argv[1])
except py_compile.PyCompileError as e:
    print("SYNTAX ERROR:", e)
    sys.exit(1)
