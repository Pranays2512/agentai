package ai.agent.memory;

import ai.agent.core.AgentConfig;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.logging.Logger;

/**
 * MemoryStore — long-term persistent memory backed by a local JSON file.
 * No external dependencies — uses hand-rolled JSON read/write.
 */
public class MemoryStore {

    private static final Logger LOG = Logger.getLogger(MemoryStore.class.getName());

    private final String dbPath;
    private final Map<String, String> facts = new LinkedHashMap<>();

    public MemoryStore(AgentConfig.MemoryConfig config) {
        this.dbPath = config.longTermDb();
    }

    public void load() {
        try {
            Path p = Path.of(dbPath);
            if (Files.exists(p)) {
                String content = Files.readString(p);
                // Simple line-by-line parse of our own serialization format
                for (String line : content.split("\n")) {
                    line = line.trim();
                    if (line.startsWith("\"") && line.contains("\":\"")) {
                        int sep = line.indexOf("\":\"");
                        String k = line.substring(1, sep);
                        String v = line.substring(sep + 3, line.endsWith("\",") || line.endsWith("\"")
                                ? line.lastIndexOf('"')
                                : line.length());
                        facts.put(unescape(k), unescape(v));
                    }
                }
                LOG.info("Loaded " + facts.size() + " memory entries from " + dbPath);
            }
        } catch (Exception e) {
            LOG.warning("Could not load memory: " + e.getMessage());
        }
    }

    public void save() {
        try {
            Path p = Path.of(dbPath);
            Files.createDirectories(p.getParent());
            StringBuilder sb = new StringBuilder("{\n");
            boolean first = true;
            for (Map.Entry<String, String> e : facts.entrySet()) {
                if (!first)
                    sb.append(",\n");
                sb.append("  \"").append(escape(e.getKey()))
                        .append("\":\"").append(escape(e.getValue())).append("\"");
                first = false;
            }
            sb.append("\n}");
            Files.writeString(p, sb.toString());
        } catch (Exception e) {
            LOG.warning("Could not save memory: " + e.getMessage());
        }
    }

    public void store(String task, String answer) {
        String key = task.length() > 80 ? task.substring(0, 80) : task;
        facts.put(key, answer);
    }

    public String getRelevantContext(String task) {
        if (facts.isEmpty())
            return "";
        String taskLower = task.toLowerCase();
        StringBuilder sb = new StringBuilder();
        for (Map.Entry<String, String> e : facts.entrySet()) {
            for (String word : taskLower.split("\\s+")) {
                if (word.length() > 4 && e.getKey().toLowerCase().contains(word)) {
                    sb.append("Previously: ").append(e.getKey())
                            .append(" -> ").append(e.getValue()).append("\n");
                    break;
                }
            }
        }
        return sb.toString();
    }

    public int count() {
        return facts.size();
    }

    public void printSummary() {
        System.out.println("[memory] " + facts.size() + " stored facts:");
        int i = 0;
        for (Map.Entry<String, String> e : facts.entrySet()) {
            String k = e.getKey().length() > 60 ? e.getKey().substring(0, 60) + "..." : e.getKey();
            String v = e.getValue().length() > 80 ? e.getValue().substring(0, 80) + "..." : e.getValue();
            System.out.printf("  %d. %s%n     -> %s%n", ++i, k, v);
            if (i >= 10) {
                System.out.println("  ... (" + (facts.size() - 10) + " more)");
                break;
            }
        }
    }

    private static String escape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"")
                .replace("\n", "\\n").replace("\r", "\\r");
    }

    private static String unescape(String s) {
        return s.replace("\\\"", "\"").replace("\\n", "\n")
                .replace("\\r", "\r").replace("\\\\", "\\");
    }
}