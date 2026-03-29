package ai.agent.memory;

import java.util.LinkedList;

public class ShortTermMemory {
    private final int capacity;
    private final LinkedList<Message> messages = new LinkedList<>();

    public record Message(String role, String content) {}

    public ShortTermMemory(int capacity) {
        this.capacity = capacity;
    }

    public void add(String role, String content) {
        messages.add(new Message(role, content));
        while (messages.size() > capacity) {
            messages.pollFirst();
        }
    }

    public int size() {
        return messages.size();
    }
}
