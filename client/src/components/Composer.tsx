import { type FormEvent, useState } from "react";

interface Props {
  disabled: boolean;
  busy: boolean;
  placeholder: string;
  onSend: (text: string) => void;
}

const MAX = 1000;

export function Composer({ disabled, busy, placeholder, onSend }: Props) {
  const [text, setText] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!text.trim() || busy || disabled) return;
    onSend(text);
    setText("");
  };
  return (
    <form onSubmit={submit} className="flex gap-2" aria-label="Ask the guide">
      <label className="sr-only" htmlFor="chat-input">
        Ask about your results
      </label>
      <input
        id="chat-input"
        className="field flex-1"
        value={text}
        maxLength={MAX}
        disabled={disabled}
        placeholder={placeholder}
        onChange={(e) => setText(e.target.value)}
      />
      <button type="submit" className="btn-primary" disabled={disabled || busy || !text.trim()}>
        Send
      </button>
    </form>
  );
}
