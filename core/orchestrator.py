"""
Orchestrator — the central coordinator.
Runs the perception → planning → execution feedback loop.
"""

import asyncio
import time
from typing import Optional
from dataclasses import dataclass, field

from modules.browser import BrowserModule
from modules.llm_router import LLMRouter
from modules.perception import PerceptionModule
from modules.executor import ExecutorModule
from memory.store import MemoryStore


@dataclass
class TaskResult:
    task: str
    success: bool
    answer: str
    steps_taken: int
    duration_sec: float
    error: Optional[str] = None
    actions: list = field(default_factory=list)


class Orchestrator:
    """
    Central coordinator for the agentic loop.

    Loop:
        1. Receive task from user
        2. Perception: capture current state (page, screen, context)
        3. Planning:   LLM generates next action(s)
        4. Execution:  carry out actions via browser/OS modules
        5. Feedback:   update perception, check if task is done
        6. Repeat until done or max_steps reached
    """

    MAX_STEPS = 15

    def __init__(self, headless=True, model_mode="auto", ui=None, debug=False):
        self.headless = headless
        self.model_mode = model_mode
        self.ui = ui
        self.debug = debug

        self.browser = BrowserModule(headless=headless, debug=debug)
        self.llm = LLMRouter(mode=model_mode, debug=debug)
        self.perception = PerceptionModule(browser=self.browser, debug=debug)
        self.executor = ExecutorModule(browser=self.browser, debug=debug)
        self.memory = MemoryStore()

        self._started = False

    async def startup(self):
        if self._started:
            return
        self.ui.info("Starting agent modules...")
        await self.browser.start()
        self.memory.load()
        self._started = True
        self.ui.success("Agent ready.")

    async def shutdown(self):
        if self._started:
            await self.browser.stop()
            self.memory.save()
            self._started = False

    async def run_task(self, task: str) -> TaskResult:
        """Run a complete agentic task loop."""
        start = time.time()
        actions_taken = []
        step = 0

        self.ui.task_start(task)

        # Inject memory context into task
        memory_ctx = self.memory.get_context()

        try:
            while step < self.MAX_STEPS:
                step += 1
                self.ui.step(step, self.MAX_STEPS)

                # ── 1. PERCEPTION ──────────────────────────────────────────
                state = await self.perception.capture()
                if self.debug:
                    self.ui.debug(f"State: url={state.url} elements={len(state.elements)}")

                # ── 2. PLANNING ────────────────────────────────────────────
                plan = await self.llm.plan(
                    task=task,
                    state=state,
                    history=actions_taken,
                    memory=memory_ctx,
                    step=step,
                )

                if self.debug:
                    self.ui.debug(f"Plan: {plan}")

                self.ui.action(plan.action_type, plan.description)

                # ── 3. CHECK IF DONE ───────────────────────────────────────
                if plan.action_type == "DONE":
                    self.memory.store_fact(task, plan.answer)
                    duration = time.time() - start
                    return TaskResult(
                        task=task,
                        success=True,
                        answer=plan.answer,
                        steps_taken=step,
                        duration_sec=duration,
                        actions=actions_taken,
                    )

                if plan.action_type == "FAIL":
                    duration = time.time() - start
                    return TaskResult(
                        task=task,
                        success=False,
                        answer="",
                        steps_taken=step,
                        duration_sec=duration,
                        error=plan.description,
                        actions=actions_taken,
                    )

                # ── 4. EXECUTION ───────────────────────────────────────────
                exec_result = await self.executor.execute(plan)
                actions_taken.append({
                    "step": step,
                    "action": plan.action_type,
                    "description": plan.description,
                    "success": exec_result.success,
                    "output": exec_result.output,
                })

                if not exec_result.success:
                    self.ui.warn(f"Action failed: {exec_result.error}")

                # Small delay to avoid hammering pages
                await asyncio.sleep(0.5)

            # Max steps reached
            duration = time.time() - start
            return TaskResult(
                task=task,
                success=False,
                answer="",
                steps_taken=step,
                duration_sec=duration,
                error=f"Max steps ({self.MAX_STEPS}) reached without completing task.",
                actions=actions_taken,
            )

        except Exception as e:
            duration = time.time() - start
            self.ui.error(f"Task error: {e}")
            return TaskResult(
                task=task,
                success=False,
                answer="",
                steps_taken=step,
                duration_sec=duration,
                error=str(e),
                actions=actions_taken,
            )

    def status(self, ui):
        ui.info(f"Browser running: {self._started}")
        ui.info(f"LLM mode: {self.llm.mode}")
        ui.info(f"Memory entries: {self.memory.count()}")
        ui.info(f"Max steps per task: {self.MAX_STEPS}")
