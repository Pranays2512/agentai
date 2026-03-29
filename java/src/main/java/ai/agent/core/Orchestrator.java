package ai.agent.core;

import ai.agent.ipc.PythonBridge;
import ai.agent.ipc.CppBridge;
import ai.agent.memory.MemoryStore;
import ai.agent.memory.ShortTermMemory;

import java.util.*;
import java.util.logging.Logger;

public class Orchestrator {

    private static final Logger LOG = Logger.getLogger(Orchestrator.class.getName());
    private static final int MAX_STEPS = 15;

    private final AgentConfig config;
    private final PythonBridge python;
    private final CppBridge cpp;
    private final MemoryStore memory;
    private final ShortTermMemory shortTerm;
    private final TaskPlanner planner;
    private final ActionRouter router;

    private String modelMode = "auto";
    private boolean running = false;

    public Orchestrator(AgentConfig config, PythonBridge python, CppBridge cpp, MemoryStore memory) {
        this.config = config;
        this.python = python;
        this.cpp = cpp;
        this.memory = memory;
        this.shortTerm = new ShortTermMemory(config.memory.shortTermSize());
        this.planner = new TaskPlanner(python);
        this.router = new ActionRouter(python, cpp);
    }

    public void startup() throws Exception {
        LOG.info("Starting agent...");
        python.connect();
        cpp.connect();
        running = true;
        LOG.info("Agent ready.");
        System.out.println("[agent] Bridges connected. Ready.");
    }

    public void shutdown() {
        python.disconnect();
        cpp.disconnect();
        running = false;
    }

    public TaskResult runTask(String task) throws Exception {
        if (!running)
            throw new IllegalStateException("Orchestrator not started");

        long startMs = System.currentTimeMillis();
        List<Map<String, Object>> history = new ArrayList<>();

        System.out.printf("%n[task] %s%n", task);
        shortTerm.add("user", task);
        String memCtx = memory.getRelevantContext(task);

        for (int step = 1; step <= MAX_STEPS; step++) {
            System.out.printf("  [step %d/%d] ", step, MAX_STEPS);

            // 1. Perception
            Map<String, Object> state = python.getState();

            // 2. Planning — pass full history so LLM knows what already happened
            PlanAction plan = planner.plan(task, state, history, memCtx, modelMode, step);
            System.out.printf("%s — %s%n", plan.actionType(), plan.description());

            // 3. Terminal states
            if (plan.actionType().equals("DONE")) {
                shortTerm.add("assistant", plan.answer());
                memory.store(task, plan.answer());
                double dur = (System.currentTimeMillis() - startMs) / 1000.0;
                return new TaskResult(true, plan.answer(), step, dur, null, history);
            }
            if (plan.actionType().equals("FAIL")) {
                double dur = (System.currentTimeMillis() - startMs) / 1000.0;
                return new TaskResult(false, "", step, dur, plan.description(), history);
            }

            // 4. Execute
            ActionResult result = router.execute(plan);

            // 5. Record in history with output so LLM sees what happened
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("step", step);
            entry.put("action", plan.actionType());
            entry.put("description", plan.description());
            entry.put("target", plan.target());
            entry.put("success", result.success());
            entry.put("output", result.output() != null ? result.output() : "");
            history.add(entry);

            if (!result.success()) {
                System.out.printf("    [warn] %s%n", result.error());
            } else if (result.output() != null && !result.output().isBlank()) {
                // Print first 120 chars of output so user can see progress
                String preview = result.output().length() > 120
                        ? result.output().substring(0, 120) + "..."
                        : result.output();
                System.out.printf("    → %s%n", preview);
            }

            Thread.sleep(config.os.actionDelayMs());
        }

        double dur = (System.currentTimeMillis() - startMs) / 1000.0;
        return new TaskResult(false, "", MAX_STEPS, dur,
                "Max steps (" + MAX_STEPS + ") reached without completing task.", history);
    }

    public void setModelMode(String mode) {
        this.modelMode = mode;
        System.out.println("[agent] Model mode: " + mode);
    }

    public void printStatus() {
        System.out.println("[status]");
        System.out.println("  running:        " + running);
        System.out.println("  model mode:     " + modelMode);
        System.out.println("  memory entries: " + memory.count());
        System.out.println("  short-term ctx: " + shortTerm.size() + " messages");
        System.out.println("  python bridge:  " + (python.isConnected() ? "connected" : "disconnected"));
        System.out.println("  cpp bridge:     " + (cpp.isConnected() ? "connected" : "disconnected"));
    }

    public MemoryStore getMemory() {
        return memory;
    }
}