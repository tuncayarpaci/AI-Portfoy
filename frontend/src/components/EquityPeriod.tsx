import { TickMarkType, type Time } from 'lightweight-charts';
import type { EquityPoint } from '../types/api';

const zone = 'Europe/Istanbul';
const date = new Intl.DateTimeFormat('tr-TR', {
  timeZone: zone, day: 'numeric', month: 'short', year: 'numeric',
});
const day = new Intl.DateTimeFormat('tr-TR', { timeZone: zone, day: 'numeric', month: 'short' });
const clock = new Intl.DateTimeFormat('tr-TR', { timeZone: zone, hour: '2-digit', minute: '2-digit' });

function timestamp(seconds: number) {
  return date.format(seconds * 1000) + ' ' + clock.format(seconds * 1000);
}

export const equityTimeOptions = {
  localization: {
    locale: 'tr-TR',
    timeFormatter: (time: Time) => timestamp(Number(time)),
  },
  timeScale: {
    borderColor: '#223047',
    timeVisible: true,
    secondsVisible: false,
    // İki kenarı sabitleyince minimum aralık, sabit 0,5 piksel yerine
    // çizim alanının genişliği / toplam ölçüm sayısı olarak hesaplanır.
    fixLeftEdge: true,
    fixRightEdge: true,
    lockVisibleTimeRangeOnResize: true,
    tickMarkFormatter: (time: Time, type: TickMarkType) =>
      (type >= TickMarkType.Time ? clock : day).format(Number(time) * 1000),
  },
};

export function EquityPeriod({ series }: { series: EquityPoint[][] }) {
  let first = Infinity;
  let last = -Infinity;
  for (const points of series) {
    for (const { time, value } of points) {
      if (!Number.isFinite(time) || !Number.isFinite(value)) continue;
      first = Math.min(first, time);
      last = Math.max(last, time);
    }
  }
  if (first >= last) return null;
  return (
    <p className="equity-period">
      <span>{timestamp(first)}</span> – <span>{timestamp(last)}</span> · İstanbul
    </p>
  );
}
