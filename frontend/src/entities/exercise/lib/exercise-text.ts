type Json = Record<string, unknown>;

const TEXT_KEYS = ['instruction', 'title', 'question', 'expression', 'text', 'word'];
const EDIT_KEYS = ['question', 'expression', 'text', 'instruction', 'word'];

export function textKeyOf(body: Json): string {
  return EDIT_KEYS.find((key) => typeof body[key] === 'string') ?? 'text';
}

export function exerciseText(body: Json): string {
  const parts: string[] = [];
  TEXT_KEYS.forEach((key) => {
    const value = body[key];
    if (typeof value === 'string' && value.trim()) {
      parts.push(value.trim());
    }
  });
  if (Array.isArray(body.items)) {
    body.items.forEach((item) => parts.push(String(item)));
  }
  return parts.length > 0 ? parts.join('\n') : JSON.stringify(body);
}

export function answerText(answer: Json | null | undefined): string {
  if (!answer) {
    return '';
  }
  if (typeof answer.text === 'string') {
    return answer.text;
  }
  if (Array.isArray(answer.items)) {
    return answer.items.map(String).join(', ');
  }
  return JSON.stringify(answer);
}
