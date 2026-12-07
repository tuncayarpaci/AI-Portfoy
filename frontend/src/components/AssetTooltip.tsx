import React, { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { getAssetInfo } from '../utils/assetInfo';

export interface AssetTooltipProps {
  symbol: string;
  assetType?: string;
  displayName?: string;
  children: React.ReactNode;
  className?: string;
}

interface TooltipCoords {
  top: number;
  left: number;
  placement: 'top' | 'bottom';
}

const VIEWPORT_PADDING = 12;
const TOOLTIP_GAP = 8;

export const AssetTooltip: React.FC<AssetTooltipProps> = ({
  symbol,
  assetType,
  displayName,
  children,
  className,
}) => {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<TooltipCoords>({ top: 0, left: 0, placement: 'top' });
  const triggerRef = useRef<HTMLSpanElement | null>(null);
  const tooltipRef = useRef<HTMLDivElement | null>(null);
  const tooltipId = useId();

  const info = getAssetInfo(symbol, assetType, displayName);

  const updatePosition = useCallback(() => {
    const triggerEl = triggerRef.current;
    if (!triggerEl) return;

    const rect = triggerEl.getBoundingClientRect();
    const tooltipRect = tooltipRef.current?.getBoundingClientRect();
    const tipWidth = tooltipRect && tooltipRect.width > 0 ? tooltipRect.width : 280;
    const tipHeight = tooltipRect && tooltipRect.height > 0 ? tooltipRect.height : 96;

    const vw = window.innerWidth || 1024;
    const vh = window.innerHeight || 768;

    let placement: 'top' | 'bottom' = 'top';
    let top = rect.top - tipHeight - TOOLTIP_GAP;
    if (top < VIEWPORT_PADDING && rect.bottom + TOOLTIP_GAP + tipHeight <= vh - VIEWPORT_PADDING) {
      placement = 'bottom';
      top = rect.bottom + TOOLTIP_GAP;
    } else if (top < VIEWPORT_PADDING) {
      placement = 'bottom';
      top = Math.min(rect.bottom + TOOLTIP_GAP, Math.max(VIEWPORT_PADDING, vh - tipHeight - VIEWPORT_PADDING));
    }

    let left = rect.left + rect.width / 2 - tipWidth / 2;
    if (left + tipWidth > vw - VIEWPORT_PADDING) {
      left = vw - tipWidth - VIEWPORT_PADDING;
    }
    if (left < VIEWPORT_PADDING) {
      left = VIEWPORT_PADDING;
    }

    setCoords({ top, left, placement });
  }, []);

  useLayoutEffect(() => {
    if (!open) return;
    updatePosition();
  }, [open, updatePosition, info.symbol, info.name, info.description]);

  useEffect(() => {
    if (!open) return;
    const handleClose = () => setOpen(false);
    window.addEventListener('scroll', handleClose, true);
    window.addEventListener('resize', handleClose);
    return () => {
      window.removeEventListener('scroll', handleClose, true);
      window.removeEventListener('resize', handleClose);
    };
  }, [open]);

  const handleOpen = () => setOpen(true);
  const handleClose = () => setOpen(false);
  const handleKeyDown = (e: React.KeyboardEvent<HTMLSpanElement>) => {
    if (e.key === 'Escape' && open) {
      setOpen(false);
    }
  };

  return (
    <>
      <span
        ref={triggerRef}
        tabIndex={0}
        className={className ? `asset-tooltip-trigger ${className}` : 'asset-tooltip-trigger'}
        aria-describedby={open ? tooltipId : undefined}
        onMouseEnter={handleOpen}
        onMouseLeave={handleClose}
        onFocus={handleOpen}
        onBlur={handleClose}
        onKeyDown={handleKeyDown}
      >
        {children}
      </span>

      {open &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={tooltipRef}
            id={tooltipId}
            role="tooltip"
            data-placement={coords.placement}
            className="asset-tooltip-card"
            style={{ top: coords.top, left: coords.left }}
          >
            <div className="asset-tooltip-head">
              <span className="asset-tooltip-symbol mono">{info.symbol}</span>
              <span className="asset-tooltip-cat">{info.category}</span>
            </div>
            <div className="asset-tooltip-name">{info.name}</div>
            <p className="asset-tooltip-desc">{info.description}</p>
          </div>,
          document.body,
        )}
    </>
  );
};
