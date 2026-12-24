/** One clock drives every animation, so hit-stop, combat speed and fast-forward affect everything alike. */
type Job = { t: number; d: number; f: (k: number) => void; done: () => void };
export const ease = {
  linear: (k: number) => k,
  out: (k: number) => 1 - (1 - k) ** 3,
  in: (k: number) => k * k * k,
  inOut: (k: number) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2),
  back: (k: number) => 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2,
  hump: (k: number) => Math.sin(Math.PI * k),
};
class Clock {
  speed = 1; rush = false; time = 0;
  private stop = 0;
  private jobs = new Set<Job>();
  tick(ms: number): number {
    ms = Math.min(ms, 60);
    if (this.rush) this.stop = 0;
    if (this.stop > 0) { this.stop -= ms; return 0; }
    const dt = ms * (this.rush ? 9 : this.speed);
    this.time += dt;
    for (const j of [...this.jobs]) {
      j.t += dt;
      const k = Math.min(1, j.t / j.d);
      j.f(k);
      if (k >= 1) { this.jobs.delete(j); j.done(); }
    }
    return dt;
  }
  tween(ms: number, f: (k: number) => void, e: (k: number) => number = ease.out): Promise<void> {
    return new Promise((done) => this.jobs.add({ t: 0, d: Math.max(1, ms), f: (k) => f(e(k)), done }));
  }
  wait(ms: number) { return this.tween(ms, () => {}, ease.linear); }
  hitStop(ms: number) { this.stop = Math.max(this.stop, ms); }
}
export const clock = new Clock();
