import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AssetTooltip } from '../components/AssetTooltip';
import { getAssetInfo } from '../utils/assetInfo';

describe('AssetTooltip', () => {
  it('EWG sembolü için hover ile Almanya DAX ETF Türkçe açıklamasını açar ve mouseLeave ile kapatır', () => {
    render(
      <AssetTooltip symbol="EWG" assetType="WORLD_STOCK">
        <strong>EWG</strong>
      </AssetTooltip>,
    );

    const trigger = screen.getByText('EWG');
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();

    fireEvent.mouseEnter(trigger);
    const tooltip = screen.getByRole('tooltip');
    expect(tooltip).toBeInTheDocument();
    expect(tooltip).toHaveTextContent('iShares MSCI Germany ETF (Almanya DAX)');
    expect(tooltip).toHaveTextContent("Almanya'nın en büyük halka açık şirketlerini");

    fireEvent.mouseLeave(trigger);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('AFT TEFAS fonu için hover ile Türkçe fon açıklamasını gösterir ve kapatır', () => {
    render(
      <AssetTooltip symbol="AFT" assetType="TEFAS_FUND">
        <strong>AFT</strong>
      </AssetTooltip>,
    );

    const trigger = screen.getByText('AFT');
    fireEvent.mouseEnter(trigger);

    const tooltip = screen.getByRole('tooltip');
    expect(tooltip).toHaveTextContent('TEFAS Fon');
    expect(tooltip).toHaveTextContent('Ak Portföy Yeni Teknolojiler');

    fireEvent.mouseLeave(trigger);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('THYAO.IS BIST hissesi için sektör ve Türkçe açıklama gösterir', () => {
    render(
      <AssetTooltip symbol="THYAO.IS" assetType="BIST_STOCK">
        <strong>THYAO.IS</strong>
      </AssetTooltip>,
    );

    const trigger = screen.getByText('THYAO.IS');
    fireEvent.mouseEnter(trigger);

    const tooltip = screen.getByRole('tooltip');
    expect(tooltip).toHaveTextContent('Türk Hava Yolları');
    expect(tooltip).toHaveTextContent('havayolu');

    fireEvent.mouseLeave(trigger);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('bilinmeyen sembol için displayName ve assetType üzerinden anlaşılır Türkçe açıklama üretir', () => {
    render(
      <AssetTooltip symbol="TOASO.IS" assetType="BIST_STOCK" displayName="Tofaş Oto Fabrikası">
        <strong>TOASO.IS</strong>
      </AssetTooltip>,
    );

    const trigger = screen.getByText('TOASO.IS');
    fireEvent.mouseEnter(trigger);

    const tooltip = screen.getByRole('tooltip');
    expect(tooltip).toHaveTextContent('Tofaş Oto Fabrikası');
    expect(tooltip).toHaveTextContent("Borsa İstanbul'da (BIST)");

    fireEvent.mouseLeave(trigger);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('klavye odağı (focus/blur) ve Escape tuşu ile erişilebilir şekilde açılıp kapanır', () => {
    render(
      <AssetTooltip symbol="BTCUSDT" assetType="CRYPTO_SPOT">
        <strong>BTCUSDT</strong>
      </AssetTooltip>,
    );

    const trigger = screen.getByText('BTCUSDT').parentElement as HTMLElement;
    fireEvent.focus(trigger);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Bitcoin (BTC)');

    fireEvent.keyDown(trigger, { key: 'Escape' });
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();

    fireEvent.focus(trigger);
    expect(screen.getByRole('tooltip')).toBeInTheDocument();
    fireEvent.blur(trigger);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('getAssetInfo faiz kasaları ve .IS uzantısız BIST sembollerini doğru çözer', () => {
    expect(getAssetInfo('USD Faiz %4.5', 'INTEREST').symbol).toBe('VAULT_USD');
    expect(getAssetInfo('TRY Faiz %45', 'INTEREST').symbol).toBe('VAULT_TRY');
    expect(getAssetInfo('THYAO').symbol).toBe('THYAO.IS');
    expect(getAssetInfo('GMR', 'TEFAS_FUND', 'Inveo Portföy İkinci Hisse Fonu').category).toBe(
      'TEFAS Fon',
    );
  });
});
