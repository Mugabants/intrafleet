/** Where a two-step code is typed: six digits from the app, or a longer recovery code. */
export function CodeField({ label, value, onChange, recovery }: { label: string; value: string; onChange: (v: string) => void; recovery?: boolean }) {
  return (
    <label className="block text-[13px] font-semibold text-ops-ink2">
      {label}
      <input
        key={recovery ? "recovery" : "app"} // a fresh box, so the phone shows the right keyboard
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoFocus
        required
        inputMode={recovery ? "text" : "numeric"}
        autoComplete={recovery ? "off" : "one-time-code"}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        maxLength={40}
        placeholder={recovery ? "xxxx-xxxx-xxxx-xxxx" : "123 456"}
        className="mt-1.5 h-11 w-full rounded-md border border-ops-line bg-ops-panel px-3 font-mono text-[16px] font-normal tracking-[0.08em] text-ops-ink placeholder:text-ops-faint focus:border-ops-blue"
      />
    </label>
  );
}
