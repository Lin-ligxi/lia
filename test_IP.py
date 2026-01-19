import requests
from bs4 import BeautifulSoup

# 目标页面：美的吧
url = "https://tieba.baidu.com/p/9616858430"

# 模拟浏览器请求
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def test_scrape():
    try:
        print("正在请求页面...")
        response = requests.get(url, headers=headers, timeout=10)

        # 检查状态码
        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return

        print("页面获取成功，开始解析...")
        soup = BeautifulSoup(response.text, 'html.parser')

        # 方法1：查找包含“IP属地”的所有文本
        elements = soup.find_all(string=lambda text: text and "IP属地" in text)

        if not elements:
            print("⚠️ 页面中未找到包含“IP属地”的内容。")
            print("可能是页面结构变化，或你需要登录/绕过反爬。")
            return

        print(f"✅ 找到 {len(elements)} 处“IP属地”信息：")
        for elem in elements:
            # 提取冒号后的地区名（注意中文冒号）
            if '：' in elem:  # 中文冒号
                location = elem.split('：')[-1].strip()
                print(f"📍 地区：{location}")
            else:
                print(f"📝 原文：{elem.strip()}")

    except requests.exceptions.RequestException as e:
        print(f"❌ 网络请求出错：{e}")
    except Exception as e:
        print(f"❌ 其他错误：{e}")


# 运行测试
if __name__ == '__main__':
    test_scrape()
