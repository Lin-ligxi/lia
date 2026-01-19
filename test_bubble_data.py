# test_bubble_api.py
# 🚀 气泡图专用调试脚本 - 完整独立版
# 目标：真实查询数据库，输出 X=负面率(0~1), Y=讨论量, size=增长率%，绝不伪造数据！

import pymysql
from datetime import datetime, timedelta
import json

# ========== 数据库配置（请根据实际情况修改）==========
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '12345678',      # ← 改成你的密码
    'database': 'meidi_data',    # ← 改成你的数据库名
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}

# ========== 查询参数配置 ==========
TABLE_NAME = 'meidi_posts'
CATEGORY_FIELD = 'product_category'   # 必须和数据库字段一致
SENTIMENT_FIELD = 'sentiment'         # 如 '正面'/'负面'/'中性'
POST_TIME_FIELD = 'post_time'
NEGATIVE_LABEL = '负面'               # 标签必须完全匹配
PRODUCTS = ['空调', '冰箱', '厨房电器', '热水器']  # 只分析这些品类

def main():
    print("🔍 开始调试：气泡图数据生成逻辑\n")
    print(f"📌 正在连接数据库: {DB_CONFIG['database']}@{DB_CONFIG['host']}")

    conn = None
    bubble_data = []  # 最终结果

    try:
        # --- 1. 连接数据库 ---
        conn = pymysql.connect(**DB_CONFIG)
        cursor = conn.cursor()
        print("✅ 数据库连接成功\n")

        # --- 2. 时间范围：最近6个月 ---
        today = datetime.now()
        end_date = today.replace(day=1)                    # 当前月第一天
        start_date = (end_date - timedelta(days=180)).replace(day=1)

        this_month = end_date.strftime('%Y-%m')
        last_month = (end_date - timedelta(days=1)).strftime('%Y-%m')
        two_months_ago = (end_date - timedelta(days=61)).strftime('%Y-%m')

        print(f"📅 分析时间范围: {start_date} 至 {end_date}")
        print(f"📊 对比周期: {two_months_ago} → {last_month} → {this_month}")
        print(f"🔧 分析产品: {PRODUCTS}\n")

        for product in PRODUCTS:
            print(f"📦 正在处理产品: '{product}'")

            # --- 3. 查询近6个月总数据 ---
            sql_6m = f"""
                SELECT 
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN `{SENTIMENT_FIELD}` = %s THEN 1 ELSE 0 END) AS negative_count
                FROM `{TABLE_NAME}`
                WHERE `{CATEGORY_FIELD}` = %s
                  AND `{POST_TIME_FIELD}` >= %s 
                  AND `{POST_TIME_FIELD}` < %s
            """
            try:
                cursor.execute(sql_6m, (NEGATIVE_LABEL, product, start_date, end_date))
                result_6m = cursor.fetchone()

                if not result_6m:
                    print(f"  ⚠️  查询无返回（可能表空）\n")
                    continue

                total_count = int(result_6m['total_count'])
                negative_count = int(result_6m['negative_count']) if result_6m['negative_count'] is not None else 0

                if total_count == 0:
                    print(f"  ⚠️  无相关帖子，跳过\n")
                    continue

                negative_ratio = round(negative_count / total_count, 3)
                print(f"  ├─ 总讨论量: {total_count}")
                print(f"  ├─ 负面数量: {negative_count}")
                print(f"  ├─ 负面率: {negative_ratio:.1%}")

            except Exception as e:
                print(f"  ❌ 查询6个月数据出错: {e}")
                continue

            # --- 4. 上月负面数 ---
            try:
                cursor.execute(f"""
                    SELECT SUM(CASE WHEN `{SENTIMENT_FIELD}` = %s THEN 1 ELSE 0 END) AS cnt
                    FROM `{TABLE_NAME}`
                    WHERE `{CATEGORY_FIELD}` = %s
                      AND `{POST_TIME_FIELD}` >= %s AND `{POST_TIME_FIELD}` < %s
                """, (NEGATIVE_LABEL, product, f"{last_month}-01", f"{this_month}-01"))
                row_last = cursor.fetchone()
                last_neg = int(row_last['cnt']) if row_last and row_last['cnt'] is not None else 0
                print(f"  ├─ 上月负面数: {last_neg}")
            except Exception as e:
                print(f"  ❌ 查询上月数据失败: {e}")
                last_neg = 0

            # --- 5. 上上月负面数 ---
            try:
                cursor.execute(f"""
                    SELECT SUM(CASE WHEN `{SENTIMENT_FIELD}` = %s THEN 1 ELSE 0 END) AS cnt
                    FROM `{TABLE_NAME}`
                    WHERE `{CATEGORY_FIELD}` = %s
                      AND `{POST_TIME_FIELD}` >= %s AND `{POST_TIME_FIELD}` < %s
                """, (NEGATIVE_LABEL, product, f"{two_months_ago}-01", f"{last_month}-01"))
                row_prev = cursor.fetchone()
                prev_neg = int(row_prev['cnt']) if row_prev and row_prev['cnt'] is not None else 0
                print(f"  ├─ 上上月负面数: {prev_neg}")
            except Exception as e:
                print(f"  ❌ 查询上上月数据失败: {e}")
                prev_neg = 0

            # --- 6. 计算增长率 ---
            if prev_neg > 0:
                growth_rate = (last_neg - prev_neg) / prev_neg
            elif last_neg > 0:
                growth_rate = 1.0
            else:
                growth_rate = 0.0

            bubble_size = abs(growth_rate) * 100
            print(f"  └─ 负面情绪增长率: {growth_rate:+.1%} → 气泡大小: {bubble_size:.1f}%\n")

            # ✅ 添加真实点（不是模拟！）
            bubble_data.append([
                negative_ratio,           # X: 负面率 (0~1)
                total_count,              # Y: 讨论总量
                round(bubble_size, 1),    # size: 增长率%
                product                   # label
            ])

        # ===== 输出最终结果 =====
        print("="*60)
        if bubble_data:
            print("🎉 【气泡图】数据生成成功！以下是 ECharts 可用格式：\n")
            print(json.dumps(bubble_data, indent=2, ensure_ascii=False))
            print(f"\n📈 共 {len(bubble_data)} 个产品有有效数据")
            print("\n💡 提示：可将上面的数据复制到 test_bubble_page.html 中测试可视化效果")
        else:
            print("❌ 【失败】未生成任何气泡图数据，请检查以下问题：")
            print("   1. product_category 字段值是否与 PRODUCTS 完全一致？")
            print("   2. sentiment 是否包含 '" + NEGATIVE_LABEL + "' 标签？")
            print("   3. post_time 是否有近6个月的数据？")
            print("   4. 表名或字段名拼写错误？")
            print("   5. 数据库中是否有足够记录？")

    except Exception as e:
        print("🔴 【严重】数据库连接失败或程序异常！")
        print(f"📝 错误信息: {e}")
        print("\n💡 请检查：")
        print("   - MySQL 是否已启动？")
        print("   - 用户名、密码、数据库名是否正确？")
        print("   - 是否安装 pymysql？→ pip install pymysql")

    finally:
        if conn and conn.open:
            conn.close()
            print("\n🔗 数据库连接已关闭")

if __name__ == '__main__':
    main()
