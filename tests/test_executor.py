import unittest

from app.executor import execute


class TestExecutor(unittest.TestCase):
    def test_passing_implementation_and_tests(self):
        text = """`calculator.py`
```python
def add(a, b):
    return a + b
```

`test_calculator.py`
```python
import unittest
from calculator import add


class TestAdd(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
```
"""
        result = execute(text, timeout=10)
        self.assertEqual(result["evidence"], "EXECUTED_PASSED")

    def test_failing_test(self):
        text = """`test_fail.py`
```python
import unittest


class TestFail(unittest.TestCase):
    def test_bad(self):
        self.assertEqual(1, 2)
```
"""
        result = execute(text, timeout=10)
        self.assertEqual(result["evidence"], "EXECUTED_FAILED")

    def test_fake_test_log_without_code_is_not_executed(self):
        text = "Implementation complete.\nRan 6 tests in 0.002s\n\nOK\n"
        result = execute(text, timeout=10)
        self.assertEqual(result["evidence"], "NOT_EXECUTED")

    def test_importing_os_is_blocked(self):
        text = """`app.py`
```python
import os

print(os.getcwd())
```
"""
        result = execute(text, timeout=10)
        self.assertEqual(result["evidence"], "NOT_EXECUTED")
        self.assertIn("blocked", result["reason"])

    def test_single_file_with_function_and_unittest_class(self):
        text = """`calculator.py`
```python
import unittest


def add(a, b):
    return a + b


class TestAdd(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(1, 2), 3)
```
"""
        result = execute(text, timeout=10)
        self.assertEqual(result["evidence"], "EXECUTED_PASSED")

    def test_infinite_loop_times_out(self):
        text = """`test_loop.py`
```python
import unittest


class TestLoop(unittest.TestCase):
    def test_loop(self):
        while True:
            pass
```
"""
        result = execute(text, timeout=1)
        self.assertEqual(result["evidence"], "EXECUTED_FAILED")


if __name__ == "__main__":
    unittest.main()
