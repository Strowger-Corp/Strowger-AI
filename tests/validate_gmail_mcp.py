"""Validate Gmail MCP integration structure without runtime imports."""

import ast
import re


def check_file_contains(filepath, pattern, description):
    """Check if a file contains a pattern (regex)."""
    with open(filepath) as f:
        content = f.read()
    if re.search(pattern, content, re.MULTILINE):
        print(f"✓ {filepath}: {description}")
        return True
    print(f"✗ {filepath}: {description}")
    return False


def check_function_exists(filepath, func_name):
    """Check if a function is defined in a file."""
    with open(filepath) as f:
        tree = ast.parse(f.read())
    
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            print(f"✓ {filepath}: Function '{func_name}' defined")
            return True
    
    print(f"✗ {filepath}: Function '{func_name}' not found")
    return False


def check_class_exists(filepath, class_name):
    """Check if a class is defined in a file."""
    with open(filepath) as f:
        tree = ast.parse(f.read())
    
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            print(f"✓ {filepath}: Class '{class_name}' defined")
            return True
    
    print(f"✗ {filepath}: Class '{class_name}' not found")
    return False


def main():
    print("=" * 70)
    print("Gmail MCP Integration Structure Validation")
    print("=" * 70)
    
    all_pass = True
    
    # 1. Validate app/services/mcp/gmail.py
    print("\n[1] Gmail Service (app/services/mcp/gmail.py)")
    all_pass &= check_class_exists("app/services/mcp/gmail.py", "MockEmailClient")
    all_pass &= check_function_exists("app/services/mcp/gmail.py", "gmail_save_draft")
    all_pass &= check_function_exists("app/services/mcp/gmail.py", "gmail_list_drafts")
    all_pass &= check_function_exists("app/services/mcp/gmail.py", "gmail_send_draft")
    all_pass &= check_function_exists("app/services/mcp/gmail.py", "setup_gmail_service")
    
    # 2. Validate app/services/mcp/tools.py
    print("\n[2] Tools Registry (app/services/mcp/tools.py)")
    all_pass &= check_file_contains(
        "app/services/mcp/tools.py",
        r"@register_tool\s+async def gmail_save_draft",
        "gmail_save_draft registered"
    )
    all_pass &= check_file_contains(
        "app/services/mcp/tools.py",
        r"from app.services.mcp.gmail import gmail_save_draft as _gmail_save_draft",
        "gmail_save_draft imported from gmail.py"
    )
    
    # 3. Validate app/nodes/email_reply.py
    print("\n[3] Email Reply Node (app/nodes/email_reply.py)")
    all_pass &= check_file_contains(
        "app/nodes/email_reply.py",
        r"await mcp_tools\.gmail_save_draft",
        "gmail_save_draft called in email_reply_node"
    )
    all_pass &= check_file_contains(
        "app/nodes/email_reply.py",
        r'result\[\"draft_ids\"\]',
        "draft_ids added to result"
    )
    all_pass &= check_file_contains(
        "app/nodes/email_reply.py",
        r'result\[\"draft_count\"\]',
        "draft_count added to result"
    )
    
    # 4. Validate app/core/orchestrator.py
    print("\n[4] Orchestrator (app/core/orchestrator.py)")
    all_pass &= check_file_contains(
        "app/core/orchestrator.py",
        r"from app.services.mcp.gmail import setup_gmail_service",
        "setup_gmail_service imported"
    )
    all_pass &= check_file_contains(
        "app/core/orchestrator.py",
        r"setup_gmail_service\(\)",
        "setup_gmail_service() called in __init__"
    )
    
    # Summary
    print("\n" + "=" * 70)
    if all_pass:
        print("✓✓✓ All validations PASSED ✓✓✓")
        print("Gmail MCP integration structure is correct!")
    else:
        print("✗✗✗ Some validations FAILED ✗✗✗")
    print("=" * 70)
    
    return all_pass


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
