import React from 'react';

interface SvgSparklineProps {
  points: number[];
  strike?: number;
  width?: number;
  height?: number;
  positive?: boolean;
  strokeWidth?: number;
}

export const SvgSparkline: React.FC<SvgSparklineProps> = ({
  points,
  strike,
  width = 240,
  height = 36,
  positive,
  strokeWidth = 2,
}) => {
  if (!points || points.length < 2) {
    return (
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
        <line
          x1={0}
          y1={height / 2}
          x2={width}
          y2={height / 2}
          stroke="#334155"
          strokeDasharray="3 3"
          strokeWidth={1}
        />
      </svg>
    );
  }

  const allValues = typeof strike === 'number' && Number.isFinite(strike) ? [...points, strike] : points;
  const minVal = Math.min(...allValues);
  const maxVal = Math.max(...allValues);
  const span = maxVal - minVal || 1;
  const padY = 4;
  const usableH = height - padY * 2;

  const mapY = (v: number) => padY + ((maxVal - v) / span) * usableH;
  const stepX = width / (points.length - 1);

  const polyPoints = points
    .map((v, idx) => `${(idx * stepX).toFixed(1)},${mapY(v).toFixed(1)}`)
    .join(' ');

  const isUp =
    typeof positive === 'boolean'
      ? positive
      : points[points.length - 1] >= (typeof strike === 'number' ? strike : points[0]);

  const strokeColor = isUp ? '#34d399' : '#f87171';
  const strikeY = typeof strike === 'number' && Number.isFinite(strike) ? mapY(strike) : null;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
      {strikeY !== null && (
        <line
          x1={0}
          y1={strikeY.toFixed(1)}
          x2={width}
          y2={strikeY.toFixed(1)}
          stroke="#475569"
          strokeDasharray="3 3"
          strokeWidth={1}
        />
      )}
      <polyline
        fill="none"
        stroke={strokeColor}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
        points={polyPoints}
      />
    </svg>
  );
};
