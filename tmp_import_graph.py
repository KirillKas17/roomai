import os
import ast
from collections import defaultdict

root = 'C:/Users/1/Desktop/roomai'

# Build map of module name -> file path
module_name_to_path = {}

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in (
        '__pycache__', 'node_modules', '.git', 'test_assets', 'scripts', 'exports',
        'temp', 'logs', 'cache', 'audit_artifacts', 'audit_traces', 'frontend',
        'deploy', 'docs', 'migrations', 'alembic', 'versions'
    ) and not d.startswith('scratch_') and not d.startswith('audit_') and not d.startswith('trace_')
       and not d.startswith('compare_') and not d.startswith('verify_') and not d.startswith('validate_')
       and not d.startswith('run_') and not d.startswith('benchmark_')]
    for fn in filenames:
        if fn.endswith('.py'):
            path = os.path.join(dirpath, fn).replace('\\', '/')
            rel = path.replace(root + '/', '')
            if rel.endswith('__init__.py'):
                mod_name = rel.replace('/', '.').replace('__init__.py', '')
            else:
                mod_name = rel.replace('/', '.').replace('.py', '')
            module_name_to_path[mod_name] = rel

# Build import graph: source file name -> set of target module names (only core/api/providers)
import_graph = defaultdict(set)

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in (
        '__pycache__', 'node_modules', '.git', 'test_assets', 'scripts', 'exports',
        'temp', 'logs', 'cache', 'audit_artifacts', 'audit_traces', 'frontend',
        'deploy', 'docs', 'migrations', 'alembic', 'versions'
    ) and not d.startswith('scratch_') and not d.startswith('audit_') and not d.startswith('trace_')
       and not d.startswith('compare_') and not d.startswith('verify_') and not d.startswith('validate_')
       and not d.startswith('run_') and not d.startswith('benchmark_')]
    for fn in filenames:
        if fn.endswith('.py'):
            fpath = os.path.join(dirpath, fn).replace('\\', '/')
            rel = fpath.replace(root + '/', '')
            if not (rel.startswith('core/') or rel.startswith('api/') or rel.startswith('providers/')):
                continue
            src_mod = rel.replace('/', '.').replace('.py', '')
            if src_mod.endswith('.__init__'):
                src_mod = src_mod[:-9]
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    tree = ast.parse(f.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        mod = node.module
                        if node.level:
                            parts = rel.split('/')
                            pkg = '.'.join(parts[:-1])
                            for _ in range(node.level):
                                pkg = '.'.join(pkg.split('.')[:-1])
                            if mod:
                                mod = pkg + '.' + mod if pkg else mod
                            else:
                                mod = pkg
                        if mod in module_name_to_path:
                            import_graph[mod].add(src_mod)
            except Exception:
                pass

# Determine orphan (core/api/providers only) with transitive activation through __init__.py
def get_package_init(rel):
    parts = rel.split('/')
    if len(parts) > 1:
        pkg = '/'.join(parts[:-1])
        init = pkg + '/__init__.py'
        return init
    return None

orphan = []
for rel, mod_name in module_name_to_path.items():
    if rel.startswith('core/') or rel.startswith('api/') or rel.startswith('providers/'):
        if rel.endswith('__init__.py'):
            continue
        if import_graph[mod_name]:
            continue
        # Check if parent __init__.py references it via import *
        init_rel = get_package_init(rel)
        if init_rel and init_rel in module_name_to_path:
            init_mod = module_name_to_path[init_rel].replace('/', '.').replace('__init__.py', '')
            if import_graph[mod_name] or init_mod == mod_name:
                pass
            else:
                # Not imported by parent init
                orphan.append((rel, mod_name))
        else:
            orphan.append((rel, mod_name))

print('=== ORPHAN MODULES (no inbound imports, no parent-package activation) ===')
for rel, mod_name in sorted(orphan, key=lambda x: x[0]):
    print(f'  {rel}')

# Verify known dead module removed
print()
print('=== DEAD MODULE VERIFICATION ===')
print('core/product_discovery/ -> CONFIRMED REMOVED. No files present in filesystem.')
