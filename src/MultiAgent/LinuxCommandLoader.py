import os
import requests
import zipfile
import io
import re
from langchain_community.vectorstores import Redis
from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document

# --- 配置 ---
SILICON_TOKEN = ""  # 你的 Token
# REDIS_URL = "redis://localhost:6379"
REDIS_URL = "redis://localhost:6380"
INDEX_NAME = "linux_man_index"  # 确保和 Director.py 里的一致

# ⚠️ 修复警告：OpenAIEmbeddings 使用 'model' 参数，而不是 'model_name'
embeddings = OpenAIEmbeddings(
    openai_api_base="https://api.siliconflow.cn/v1",
    openai_api_key=SILICON_TOKEN,
    model="Qwen/Qwen3-Embedding-8B",
    check_embedding_ctx_length=False
)


def load_tldr_data():
    local_zip = "tldr.zip"
    documents = []

    # 1. 优先检查本地文件
    if os.path.exists(local_zip):
        print(f"📂 发现本地文件 {local_zip}，正在直接读取...")
        try:
            with open(local_zip, "rb") as f:
                z = zipfile.ZipFile(f)
                documents = parse_zip(z)
        except zipfile.BadZipFile:
            print("❌ 本地 tldr.zip 文件损坏，请删除后重新手动下载。")
            return
    else:
        # 2. 本地没有，尝试自动下载 (带 Header 伪装浏览器)
        print("🌐 本地未找到 tldr.zip，尝试自动下载 (GitHub)...")
        url = "https://github.com/tldr-pages/tldr/releases/latest/download/tldr.zip"
        # 或者使用代理:
        # url = "https://mirror.ghproxy.com/https://github.com/tldr-pages/tldr/releases/latest/download/tldr.zip"

        try:
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
            r = requests.get(url, headers=headers, stream=True, timeout=30)

            # 检查是否下载到了真正的 Zip (根据文件头)
            if r.status_code == 200:
                # 尝试加载内存中的 Zip
                try:
                    z = zipfile.ZipFile(io.BytesIO(r.content))
                    documents = parse_zip(z)

                    # 顺手保存到本地，下次不用下
                    with open(local_zip, "wb") as f:
                        f.write(r.content)
                    print("💾 已将下载的文件保存为 tldr.zip")

                except zipfile.BadZipFile:
                    print(f"❌ 下载失败：下载到的不是 Zip 文件。")
                    print(f"内容预览: {r.content[:100]}")  # 打印出来看看是不是 HTML 报错
                    print("💡 请尝试手动下载 tldr.zip 并放在脚本同目录下。")
                    return
            else:
                print(f"❌ 下载请求失败，状态码: {r.status_code}")
                return

        except Exception as e:
            print(f"❌ 网络请求出错: {e}")
            print("💡 建议直接手动下载 tldr.zip 并放在脚本同目录下。")
            return

    # 3. 存入 Redis
    if documents:
        print(f"✅ 解析完成，共 {len(documents)} 条命令。")
        print(f"🚀 正在存入 Redis (索引名: {INDEX_NAME})...")
        try:
            Redis.from_documents(
                documents=documents,
                embedding=embeddings,
                redis_url=REDIS_URL,
                index_name=INDEX_NAME
            )
            print("🎉 成功！Linux 知识库已构建完毕！")
        except Exception as e:
            print(f"❌ 存入 Redis 失败: {e}")
    else:
        print("⚠️ 未找到任何 Linux 命令文档。")


def parse_zip(z):
    """解析 Zip 文件的辅助函数"""
    docs = []
    # 过滤出 Linux 平台的中文或英文文档
    # tldr 结构: pages/linux/*.md (英文) 或 pages.zh/linux/*.md (中文)
    # 我们优先取英文 pages/linux/，因为最全
    target_files = [f for f in z.namelist() if f.startswith("pages/linux/") and f.endswith(".md")]

    print(f"📦 压缩包读取成功，找到 {len(target_files)} 个 Linux 命令...")

    for file_path in target_files:
        try:
            content = z.read(file_path).decode('utf-8', errors='ignore')
            cmd_name = file_path.split("/")[-1].replace(".md", "")

            # 简单的清洗
            clean_content = re.sub(r'\{\{(.*?)\}\}', r'\1', content)

            docs.append(Document(
                page_content=clean_content,
                metadata={"source": "tldr", "command": cmd_name, "os": "linux"}
            ))
        except Exception:
            continue
    return docs


if __name__ == "__main__":
    load_tldr_data()