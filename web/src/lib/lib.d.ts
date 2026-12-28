declare module "signalsmith-stretch" {
  export default function (ctx: AudioContext, o?: AudioWorkletNodeOptions): Promise<
    AudioNode & { start(): Promise<unknown>; schedule(o: object): Promise<unknown>; latency(): number | Promise<number> }
  >;
}
