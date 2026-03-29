package ai.agent.core;

import ai.agent.ipc.PythonBridge;
import ai.agent.ipc.CppBridge;
import ai.agent.memory.MemoryStore;

import java.util.Scanner;
import java.util.logging.Logger;

public class Agent {

    private static final Logger LOG = Logger.getLogger(Agent.class.getName());

    public static void main(String[] args) throws Exception {
        printBanner();

        AgentConfig config = AgentConfig.load("config/config.yaml");

        // Use accessor methods — record fields are accessed as methods in Java
        PythonBridge pythonBridge = new PythonBridge(
            config.ipc.pythonHost(), config.ipc.pythonPort()
        );
        CppBridge cppBridge = new CppBridge(
            config.ipc.cppHost(), config.ipc.cppPort()
        );

        MemoryStore memory = new MemoryStore(config.memory);
        memory.load();

        Orchestrator orchestrator = new Orchestrator(config, pythonBridge, cppBridge, memory);
        orchestrator.startup();

        if (args.length > 0 && args[0].equals("--demo")) {
            runDemo(orchestrator);
        } else if (args.length > 0 && !args[0].startsWith("--")) {
            String task = String.join(" ", args);
            TaskResult result = orchestrator.runTask(task);
            printResult(result);
        } else {
            interactiveLoop(orchestrator);
        }

        orchestrator.shutdown();
        memory.save();
        System.out.println("\nAgent stopped. Goodbye.");
    }

    private static void interactiveLoop(Orchestrator orchestrator) {
        Scanner scanner = new Scanner(System.in);
        System.out.println("\nType a task, or /help /quit /status /memory\n");

        while (true) {
            System.out.print("agent> ");
            if (!scanner.hasNextLine()) break;
            String input = scanner.nextLine().trim();

            if (input.isEmpty()) continue;
            if (input.equals("/quit") || input.equals("/exit")) break;
            if (input.equals("/help"))   { printHelp();                             continue; }
            if (input.equals("/status")) { orchestrator.printStatus();              continue; }
            if (input.equals("/memory")) { orchestrator.getMemory().printSummary(); continue; }
            if (input.startsWith("/model ")) {
                orchestrator.setModelMode(input.substring(7).trim());
                continue;
            }

            try {
                TaskResult result = orchestrator.runTask(input);
                printResult(result);
            } catch (Exception e) {
                System.err.println("[error] " + e.getMessage());
            }
        }
        scanner.close();
    }

    private static void runDemo(Orchestrator orchestrator) throws Exception {
        String[] demos = {
            "Open https://example.com and tell me the page title",
            "Search Wikipedia for 'artificial intelligence' and summarize the intro",
            "Go to https://httpbin.org/get and extract the origin IP address",
        };
        System.out.printf("Running %d demo tasks...%n%n", demos.length);
        for (int i = 0; i < demos.length; i++) {
            System.out.printf("── Demo %d/%d: %s%n", i + 1, demos.length, demos[i]);
            TaskResult r = orchestrator.runTask(demos[i]);
            printResult(r);
            Thread.sleep(1000);
        }
    }

    private static void printResult(TaskResult r) {
        System.out.println();
        if (r.success()) {
            System.out.printf("✓ Done in %d steps (%.1fs)%n", r.steps(), r.durationSec());
            System.out.println("  " + r.answer());
        } else {
            System.out.println("✗ Failed: " + r.error());
        }
        System.out.println();
    }

    private static void printBanner() {
        System.out.println("""
            ╔═══════════════════════════════════╗
            ║   AgentAI — Agentic Browser/OS    ║
            ║   Java · Python · C++             ║
            ╚═══════════════════════════════════╝
            """);
    }

    private static void printHelp() {
        System.out.println("""
            Commands:
              <task>          Run any natural language task
              /model auto     Smart routing (default)
              /model cloud    Force cloud LLM
              /model local    Force local Ollama
              /model claude   Force Claude specifically
              /model gpt      Force GPT-4o specifically
              /status         Show agent status
              /memory         Show memory summary
              /help           Show this help
              /quit           Exit
            """);
    }
}
