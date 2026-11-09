import sys
from pathlib import Path


def main():
    project_dir = Path(__file__).resolve().parent
    expected_env = project_dir / ".venv"

    print("项目目录：", project_dir)
    print("Python 版本：", sys.version.split()[0])
    print("解释器路径：", sys.executable)

    using_project_env = (
        Path(sys.prefix).resolve() == expected_env.resolve()
        and sys.prefix != sys.base_prefix
    )

    if using_project_env:
        print("检查通过：正在使用本项目的虚拟环境。")
    else:
        print("检查未通过：请在 VS Code 中选择本项目的 .venv 解释器。")


if __name__ == "__main__":
    main()