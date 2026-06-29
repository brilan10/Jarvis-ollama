import re
import sys

main_py_path = r"c:\Users\Yomiyo\Documents\JARVIS-IA-main\main.py"

with open(main_py_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_idx = -1
end_idx = -1

for i, line in enumerate(lines):
    if line.startswith("try:") and "from actions.file_processor import" in lines[i+1]:
        start_idx = i
    if start_idx != -1 and line.startswith("def get_base_dir()"):
        end_idx = i
        break

if start_idx != -1 and end_idx != -1:
    import_block = lines[start_idx:end_idx]
    
    # parse from actions.X import Y [as Z]
    # some lines are: from actions.X import Y, Z
    # let's write a robust parser
    
    lazy_class = """
class _LazyAction:
    def __init__(self, module_name, func_name):
        self.module_name = module_name
        self.func_name = func_name
        
    def __call__(self, *args, **kwargs):
        import importlib
        try:
            mod = importlib.import_module(self.module_name)
            func = getattr(mod, self.func_name)
            return func(*args, **kwargs)
        except Exception as e:
            print(f"LazyAction Error: {e}")
            return f"Error loading {self.module_name}: {e}"

"""
    lazy_defs = []
    
    for line in import_block:
        line = line.strip()
        if line.startswith("from actions.") and "import " in line:
            # from actions.module import func1, func2 as f2
            parts = line.split(" import ")
            mod_name = parts[0].replace("from ", "").strip()
            funcs_str = parts[1].strip()
            
            # split by comma
            funcs = [f.strip() for f in funcs_str.split(",")]
            for f in funcs:
                if " as " in f:
                    orig, alias = f.split(" as ")
                    orig = orig.strip()
                    alias = alias.strip()
                    lazy_defs.append(f"{alias} = _LazyAction('{mod_name}', '{orig}')\n")
                else:
                    lazy_defs.append(f"{f} = _LazyAction('{mod_name}', '{f}')\n")
                    
    # replace block
    new_lines = lines[:start_idx] + [lazy_class] + lazy_defs + ["\n\n"] + lines[end_idx:]
    
    with open(main_py_path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print(f"Replaced {len(import_block)} lines with lazy loading properties.")
else:
    print("Could not find import block.")

