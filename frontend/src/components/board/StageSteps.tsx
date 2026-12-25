import { stageStep } from "./boardList";

/**
 * Five small arrows for where a transfer is (README_TRANSFERS §4.5), in the
 * deal page's step colours: blue on your move, dark grey on someone else's.
 * Not silent: they're an image with the stage in words.
 */
export default function StageSteps({ column, label, yourMove }: { column: string; label: string; yourMove: boolean }) {
  const step = stageStep(column);
  const done = step === 6;
  return (
    <span role="img" aria-label={done ? "Completed" : `Stage ${step} of 5: ${label}`} className="inline-flex shrink-0 gap-px">
      {[1, 2, 3, 4, 5].map((n) => (
        <span
          key={n}
          className={`step-shape-small h-2 w-[15px] ${
            done || n < step ? "bg-step-done-bg" : n > step ? "bg-step-next-bg" : yourMove ? "bg-step-now-bg" : "bg-step-wait-bg"}`}
        />
      ))}
    </span>
  );
}
