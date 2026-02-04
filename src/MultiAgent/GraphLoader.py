import os
import zipfile
import asyncio
from typing import List, Optional

# 1. 使用新版 Neo4j 库 (修复黄色警告)
from langchain_neo4j import Neo4jGraph

# 2. 依然使用 experimental 的转换器，但在 Prompt 上做限制
from langchain_experimental.graph_transformers import LLMGraphTransformer
from langchain_openai import ChatOpenAI
from langchain_core.documents import Document

# --- 配置 ---
NEO4J_URI = ""
NEO4J_USER = ""
NEO4J_PASSWORD = ""
SILICON_TOKEN = ""

# --- 初始化 ---
print("☁️ 正在连接 Neo4j Aura 云数据库...")
try:
    graph = Neo4jGraph(
        url=NEO4J_URI,
        username=NEO4J_USER,
        password=NEO4J_PASSWORD
    )
    # ⚠️ 测试阶段：先清空，防止脏数据干扰
    print("🧹 正在清理旧数据...")
    graph.query("MATCH (n) DETACH DELETE n")
    print("✅ 连接成功。")
except Exception as e:
    print(f"❌ Neo4j 连接失败: {e}")
    exit()

print("🤖 正在初始化 DeepSeek-V3...")
# 关键修改：temperature=0 且指定 strict=True (如果库支持)
llm = ChatOpenAI(
    model="deepseek-ai/DeepSeek-V3",
    base_url="https://api.siliconflow.cn/v1",
    api_key=SILICON_TOKEN,
    temperature=0,
)

# 定义转换器
llm_transformer = LLMGraphTransformer(
    llm=llm,
    allowed_nodes=["Command", "Concept", "Metric", "Hardware"],
    allowed_relationships=["USED_FOR", "RELATED_TO", "MONITORS", "RUNS_ON"],
    # 💡 关键点：禁用 strict_mode 可能会减少 Pydantic 报错，
    # 但更好的方法是升级库（上面你已经做了）。
    # 如果 DeepSeek 依然返回 label，最新版的 experimental 库通常能兼容。
)


def load_graph_data():
    local_zip = "tldr.zip"
    if not os.path.exists(local_zip):
        print(f"❌ 找不到 {local_zip}")
        return

    documents = []
    with open(local_zip, "rb") as f:
        z = zipfile.ZipFile(f)
        files = [n for n in z.namelist() if n.startswith("pages/linux/") and n.endswith(".md")]

        # 🎯 只取前 3 个测试，避免报错刷屏，调通了再加
        target_files = files[:3]
        print(f"🔍 选中 {len(target_files)} 个文件进行测试...")

        for file_path in target_files:
            try:
                content = z.read(file_path).decode('utf-8', errors='ignore')
                cmd_name = file_path.split("/")[-1].replace(".md", "")
                print(f"   - 预处理: {cmd_name}")
                # 简单清洗
                import re
                clean_content = re.sub(r'\{\{(.*?)\}\}', r'\1', content)
                documents.append(Document(page_content=clean_content, metadata={"source": cmd_name}))
            except Exception:
                pass

    print(f"\n🧠 正在提取知识图谱 (调用 DeepSeek)...")
    try:
        # 核心转换
        graph_documents = llm_transformer.convert_to_graph_documents(documents)

        print(f"✨ 提取成功！")
        nodes_num = sum(len(d.nodes) for d in graph_documents)
        rels_num = sum(len(d.relationships) for d in graph_documents)
        print(f"   📊 统计: {nodes_num} 节点, {rels_num} 关系")

        if nodes_num > 0:
            print("💾 正在存入 Neo4j...")
            graph.add_graph_documents(graph_documents)
            print("🎉🎉🎉 成功！你的知识图谱复活了！")
        else:
            print("⚠️ 未提取到任何节点，可能是模型在这个文档里没找到预定义的实体。")

    except Exception as e:
        print(f"❌ 依然报错: {e}")
        print("\n💡 调试建议：如果还报 'Field required [type=missing]'，请尝试把 allowed_nodes 参数删掉，让 AI 自由发挥。")


if __name__ == "__main__":
    load_graph_data()