# run.py - 启动服务器并自动检查
import subprocess
import time
import os
import sys


def start_flask():
    # 切换到项目目录
    os.chdir('D:/fzy/毕业设计')

    # 设置环境变量
    env = os.environ.copy()
    env['FLASK_APP'] = 'app.py'
    env['FLASK_ENV'] = 'development'

    print("正在启动Flask服务器...")
    print("项目目录:", os.getcwd())
    print("Flask应用: app.py")
    print("访问地址: http://127.0.0.1:5000")
    print("-" * 50)

    # 启动Flask服务器
    try:
        # 使用虚拟环境中的Python
        python_path = r'D:\fzy\Python\毕业设计\Scripts\python.exe'
        process = subprocess.Popen(
            [python_path, '-m', 'flask', 'run'],
            env=env,
            stdout=sys.stdout,
            stderr=sys.stderr
        )

        # 等待服务器启动
        time.sleep(3)
        print("\nFlask服务器已启动！")
        print("按 Ctrl+C 停止服务器")

        # 保持运行
        process.wait()

    except KeyboardInterrupt:
        print("\n正在停止服务器...")
        process.terminate()
    except Exception as e:
        print(f"启动失败: {e}")


if __name__ == "__main__":
    start_flask()