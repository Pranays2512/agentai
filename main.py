#!/usr/bin/env python3
"""
AgentAI — Agentic Browser/OS AI
Cross-platform autonomous agent: perception → planning → execution loop.

Usage:
    python main.py                        # interactive mode
    python main.py "search for AI news"  # single task mode
    python main.py --demo                 # run built-in demo tasks
"""

import sys
import asyncio
import argparse
from core.orchestrator import Orchestrator
from ui.terminal import TerminalUI


def parse_args():
    parser = argparse.ArgumentParser(
        description="AgentAI — Agentic Browser/OS AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("task", nargs="?", help="Task to execute (optional)")
    parser.add_argument("--demo", action="store_true", help="Run demo tasks")
    parser.add_argument("--headless", action="store_true", default=True, help="Run browser headless (default: True)")
    parser.add_argument("--no-headless", dest="headless", action="store_false", help="Show browser window")
    parser.add_argument("--model", default="auto", choices=["auto", "cloud", "local"], help="LLM routing mode")
    parser.add_argument("--debug", action="store_true", help="Verbose debug output")
    return parser.parse_args()


async def main():
    args = parse_args()
    ui = TerminalUI(debug=args.debug)

    ui.banner()

    orchestrator = Orchestrator(
        headless=args.headless,
        model_mode=args.model,
        ui=ui,
        debug=args.debug,
    )

    try:
        await orchestrator.startup()

        if args.demo:
            await run_demo(orchestrator, ui)
        elif args.task:
            result = await orchestrator.run_task(args.task)
            ui.task_complete(result)
        else:
            await interactive_loop(orchestrator, ui)

    except KeyboardInterrupt:
        ui.info("\n[Ctrl+C] Shutting down agent...")
    finally:
        await orchestrator.shutdown()
        ui.info("Agent stopped. Goodbye.")


async def run_demo(orchestrator: "Orchestrator", ui: "TerminalUI"):
    demo_tasks = [
        "Open https://example.com and tell me the page title",
        "Search Wikipedia for 'artificial intelligence' and summarize the first paragraph",
        "Go to https://httpbin.org/get and extract the origin IP address",
    ]
    ui.info(f"Running {len(demo_tasks)} demo tasks...\n")
    for i, task in enumerate(demo_tasks, 1):
        ui.section(f"Demo {i}/{len(demo_tasks)}: {task}")
        result = await orchestrator.run_task(task)
        ui.task_complete(result)
        await asyncio.sleep(1)


async def interactive_loop(orchestrator: "Orchestrator", ui: "TerminalUI"):
    ui.info("Interactive mode — type a task, or 'help' / 'quit'.\n")
    while True:
        try:
            task = ui.prompt()
            if not task.strip():
                continue
            if task.strip().lower() in ("quit", "exit", "q"):
                break
            if task.strip().lower() == "help":
                ui.help()
                continue
            if task.strip().lower() == "memory":
                orchestrator.memory.show_summary(ui)
                continue
            if task.strip().lower() == "status":
                orchestrator.status(ui)
                continue

            result = await orchestrator.run_task(task)
            ui.task_complete(result)

        except (EOFError, KeyboardInterrupt):
            break


if __name__ == "__main__":
    asyncio.run(main())
