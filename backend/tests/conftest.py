import sys
from pathlib import Path

# backend/ のモジュールを `import pipeline` のように読めるようにする
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
