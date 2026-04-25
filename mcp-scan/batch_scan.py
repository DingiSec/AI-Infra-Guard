#!/usr/bin/env python3
"""
批量扫描脚本：从文件中读取项目路径，并行执行 mcp-scan，结果以项目名命名保存。

用法:
    python batch_scan.py <paths_file> [--output-dir ./results] [--workers 10]

paths_file 每行一个项目路径，例如:
    /data/mcp_server/peterableda__iceberg-mcp-server
    /data/mcp_server/owner__repo
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(description="批量并行执行 mcp-scan")
    parser.add_argument("paths_file", help="包含项目路径的文件，每行一个")
    parser.add_argument("--output-dir", default="./results", help="结果输出目录（默认: ./results）")
    parser.add_argument("--workers", type=int, default=10, help="并行线程数（默认: 10）")
    parser.add_argument("--model", default=None, help="LLM 模型名称（可选）")
    parser.add_argument("--language", default="zh", choices=["zh", "en"], help="输出语言")
    return parser.parse_args()


async def run_scan(semaphore: asyncio.Semaphore, repo_path: str, output_path: str, args) -> tuple[str, bool, str]:
    """运行单个扫描任务，返回 (项目名, 是否成功, 错误信息)"""
    project_name = Path(repo_path).name

    async with semaphore:
        cmd = [
            sys.executable, "main.py",
            "--repo", repo_path,
            "--output", output_path,
            "--language", args.language,
        ]
        if args.model:
            cmd += ["--model", args.model]

        print(f"[START] {project_name}")
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=Path(__file__).parent,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode == 0:
            print(f"[DONE]  {project_name} -> {output_path}")
            return project_name, True, ""
        else:
            err = stderr.decode(errors="replace").strip().splitlines()
            last_err = err[-1] if err else "unknown error"
            print(f"[FAIL]  {project_name}: {last_err}")
            return project_name, False, last_err


async def main():
    args = parse_args()

    paths_file = Path(args.paths_file)
    if not paths_file.exists():
        print(f"错误: 文件不存在: {paths_file}")
        sys.exit(1)

    lines = [l.strip() for l in paths_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not lines:
        print("错误: 文件中没有有效路径")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"共 {len(lines)} 个项目，并行数: {args.workers}，输出目录: {output_dir}\n")

    semaphore = asyncio.Semaphore(args.workers)
    tasks = []
    for repo_path in lines:
        project_name = Path(repo_path).name
        output_path = str(output_dir / f"{project_name}_result.json")
        tasks.append(run_scan(semaphore, repo_path, output_path, args))

    results = await asyncio.gather(*tasks)

    succeeded = [name for name, ok, _ in results if ok]
    failed = [(name, err) for name, ok, err in results if not ok]

    print(f"\n===== 完成 =====")
    print(f"成功: {len(succeeded)} / {len(results)}")
    if failed:
        print(f"失败: {len(failed)}")
        for name, err in failed:
            print(f"  - {name}: {err}")


if __name__ == "__main__":
    asyncio.run(main())
