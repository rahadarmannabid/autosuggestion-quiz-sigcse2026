def run_submission(user_code: str, function_name: str, test_cases: list) -> int:
    """
    Runs user-submitted code and prints which test cases failed.
    Returns 1 if all test cases pass, otherwise 0.
    """
    try:
        local_vars = {}
        exec(user_code, {}, local_vars)

        # Ensure the function is defined
        if function_name not in local_vars:
            print(f"❌ Function '{function_name}' not found in submitted code.")
            return 0

        func = local_vars[function_name]

        for i, case in enumerate(test_cases):
            try:
                result = func(*case["input"])
                if result != case["expected"]:
                    print(f"\n❌ Test Case {i + 1} Failed:")
                    print(f"   Input:    {case['input']}")
                    print(f"   Expected: {case['expected']}")
                    print(f"   Got:      {result}")
                    return 0
            except Exception as e:
                print(f"\n❌ Error in Test Case {i + 1}: {e}")
                print(f"   Input: {case['input']}")
                return 0

        print("✅ All test cases passed!")
        return 1

    except Exception as e:
        print(f"\n❌ Error compiling user code: {e}")
        return 0

def run_python_code(code: str) -> dict:
    """
    Safely execute Python code and capture output.
    Returns a dictionary with 'success' flag, 'output' or 'error' message.
    """
    import sys
    from io import StringIO
    import traceback
    
    # Create a StringIO object to capture output
    output_buffer = StringIO()
    error_buffer = StringIO()
    
    # Save original stdout and stderr
    original_stdout = sys.stdout
    original_stderr = sys.stderr
    
    try:
        # Redirect stdout and stderr
        sys.stdout = output_buffer
        sys.stderr = error_buffer
        
        # Create a restricted globals environment
        restricted_globals = {
            '__builtins__': __builtins__,
            '__name__': '__main__',
            '__doc__': None,
        }
        
        # Execute the code
        exec(code, restricted_globals)
        
        # Get the output
        output = output_buffer.getvalue()
        errors = error_buffer.getvalue()
        
        if errors:
            return {
                "success": False,
                "error": errors
            }
        
        return {
            "success": True,
            "output": output if output else ""
        }
        
    except Exception as e:
        # Capture the full traceback
        error_message = traceback.format_exc()
        return {
            "success": False,
            "error": error_message
        }
        
    finally:
        # Restore original stdout and stderr
        sys.stdout = original_stdout
        sys.stderr = original_stderr
        output_buffer.close()
        error_buffer.close()