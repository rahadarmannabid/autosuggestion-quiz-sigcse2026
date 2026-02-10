import os
from openai import OpenAI
from dotenv import load_dotenv  # Import dotenv to load .env file
import json
import time
import re
import ast
from compiler import run_submission

# Load environment variables from the .env file
load_dotenv()

# Ensure the OpenAI API key is loaded correctly
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise Exception("OPENAI_API_KEY environment variable not found")

# Initialize OpenAI client with the API key from environment variables
client = OpenAI(api_key=api_key)

def get_response(prompt):

    # Send a chat request to OpenAI with the user's input
    chat_completion = client.chat.completions.create(
        messages=[{"role": "system", "content": prompt}],
        model="gpt-4o-mini",  # Ensure this is the correct model version
    )

    return chat_completion.choices[0].message.content



def extract_python_code(markdown_text: str) -> str:
    match = re.search(r"```python\s*(.*?)\s*```", markdown_text, re.DOTALL)
    return match.group(1).strip() if match else markdown_text.strip()

def extract_function_name(code: str) -> str:
    try:
        tree = ast.parse(code)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("__"):
                return node.name
    except Exception:
        pass

    match = re.search(r"def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", code)
    if match and not match.group(1).startswith("__"):
        return match.group(1)
    return ""

def remove_comments(code: str) -> str:
    """
    Remove all Python comments from code (both # and ''' docstrings)
    """
    lines = code.split('\n')
    cleaned_lines = []
    in_multiline = False
    
    for line in lines:
        stripped = line.strip()
        
        # Skip docstrings
        if stripped.startswith('"""') or stripped.startswith("'''"):
            if stripped.count('"""') == 2 or stripped.count("'''") == 2:
                continue
            in_multiline = not in_multiline
            continue
        
        if in_multiline:
            continue
        
        # Remove inline comments but preserve strings with #
        if '#' in line:
            # Simple approach: remove everything after # if it's not in a string
            in_string = False
            quote_char = None
            cleaned = []
            
            for i, char in enumerate(line):
                if char in ['"', "'"] and (i == 0 or line[i-1] != '\\'):
                    if not in_string:
                        in_string = True
                        quote_char = char
                    elif char == quote_char:
                        in_string = False
                        quote_char = None
                    cleaned.append(char)
                elif char == '#' and not in_string:
                    break
                else:
                    cleaned.append(char)
            
            line = ''.join(cleaned).rstrip()
        
        if line.strip():  # Only add non-empty lines
            cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines)

def code_solution_generator(code, test_cases_text, constraints):
    """
    Tries to generate a working solution using OpenAI up to 3 times.
    Returns the working code if successful, otherwise returns 'Failed after 3 attempts.'
    """

    # Load compiler once
    try:
        with open("compiler.py", "r") as f:
            compiler_code = f.read()
        exec(compiler_code, globals())
    except Exception:
        return "Failed to load compiler"

    for attempt in range(3):
        # 1. Generate code
        prompt = (
            f"Generate a clear, step-by-step solution for the following problem:\n{code}\n"
            f"Consider the test cases: {test_cases_text} and constraints: {constraints}.\n\n"
            f"CRITICAL REQUIREMENTS:\n"
            f"1. DO NOT include ANY comments (no # comments, no docstrings, no explanations)\n"
            f"2. Write the solution in multiple clear steps, NOT as a single line or one-liner\n"
            f"3. Use descriptive variable names that explain what the values represent\n"
            f"4. Break down the logic into separate steps with intermediate variables\n"
            f"5. Use functional programming and avoid object-oriented programming\n"
            f"6. Do NOT define classes or __init__ methods. Provide exactly one top-level function.\n"
            f"7. Make the code readable through clear variable names and structure, NOT comments\n\n"
            f"Example of GOOD style (step-by-step, NO COMMENTS):\n"
            f"def two_sum(nums, target):\n"
            f"    seen = {{}}\n"
            f"    \n"
            f"    for i, num in enumerate(nums):\n"
            f"        complement = target - num\n"
            f"        \n"
            f"        if complement in seen:\n"
            f"            return [seen[complement], i]\n"
            f"        \n"
            f"        seen[num] = i\n"
            f"    \n"
            f"    return None\n\n"
            f"Example of BAD style (avoid this - too concise):\n"
            f"def two_sum(nums, target):\n"
            f"    return next((i, j) for i in range(len(nums)) for j in range(i + 1, len(nums)) if nums[i] + nums[j] == target)\n\n"
            f"Give the Python code in markdown format without additional explanation. \n"
            f"The output should only include necessary libraries (if any) and the function with clear steps.\n"
            f"Remember: ABSOLUTELY NO COMMENTS in the code.\n"
        )
        code_solution = extract_python_code(get_response(prompt))
        
        code_solution = remove_comments(code_solution)

        # 2. Extract function name
        function_name = extract_function_name(code_solution)
        if not function_name:
            continue

        # 3. Get formatted test cases
        prompt = (
            f"Format the following examples into valid Python code that defines a variable `test_cases`:\n"
            f"{test_cases_text}\n"
            f"Each test case should be a dictionary with 'input' (tuple of inputs) and 'expected' output.\n"
            f"Return markdown-formatted Python code only."
        )
        formatted_test_cases_code = extract_python_code(get_response(prompt))

        # 4. Evaluate test cases
        try:
            exec(formatted_test_cases_code, globals())  # defines `test_cases`
        except Exception:
            continue

        if not isinstance(test_cases, list):
            continue

        # 5. Run code with compiler
        try:
            result = run_submission(code_solution, function_name, test_cases)
            if result == 1:
                print("✅ Passed all test cases.")
                return code_solution
        except Exception:
            continue

    print("❌ Failed after 3 attempts.")
    return "Failed after 3 attempts."




def distractors_generator(code_snippet, problem_statement="", constraints="", test_cases="", correct_line=None, existing_distractors=None):
    """
    Generates distractors for the given code snippet using OpenAI's API.
    Uses problem context and avoids duplicates or correct answers.
    """
    existing_distractors = existing_distractors or []
    correct_line = correct_line or code_snippet

    prompt = (
        "You are generating distractor code options for a line-by-line coding quiz.\n"
        "Problem description:\n"
        f"{problem_statement}\n\n"
        "Constraints:\n"
        f"{constraints}\n\n"
        "Test cases:\n"
        f"{test_cases}\n\n"
        "Current correct line (must NOT be returned as a distractor):\n"
        f"{correct_line}\n\n"
        "Existing distractors to avoid (must NOT repeat):\n"
        f"{existing_distractors}\n\n"
        "Task: Generate TWO distinct, educationally plausible distractor lines.\n"
        "Rules:\n"
        "1) Return only a JSON array of two strings.\n"
        "2) Each line must be valid Python with proper indentation relative to the current line.\n"
        "3) Do NOT repeat the correct line or any existing distractors.\n"
        "4) Do NOT include explanations, markdown, or extra text.\n"
        "Current line context:\n"
        f"{code_snippet}\n"
    )

    for _ in range(3):
        raw = get_response(prompt)
        distractors = []
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                distractors = [str(item).strip() for item in parsed]
        except Exception:
            lines = [line.strip() for line in raw.splitlines() if line.strip()]
            distractors = lines[:2]

        cleaned = []
        for d in distractors:
            if not d:
                continue
            if d == correct_line:
                continue
            if d in existing_distractors:
                continue
            if d in cleaned:
                continue
            cleaned.append(d)

        if len(cleaned) >= 2:
            return cleaned[0], cleaned[1]

    return "", ""


# def extract_code_from_markdown(markdown: str) -> str:
#     lines = markdown.strip().splitlines()
#     code_lines = [line for line in lines if not line.strip().startswith("```")]
#     return "\n".join(code_lines)

distractors_generator("def add(a, b):\n")