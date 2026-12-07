export interface AssetInfo {
  symbol: string;
  name: string;
  category: string;
  description: string;
}

export const ASSET_INFO_MAP: Record<string, AssetInfo> = {
  // Dünya Borsaları ETF
  EWG: {
    symbol: 'EWG',
    name: 'iShares MSCI Germany ETF (Almanya DAX)',
    category: 'Dünya ETF',
    description:
      "Almanya'nın en büyük halka açık şirketlerini (SAP, Siemens, Allianz vb.) takip eden borsa yatırım fonudur. ABD borsasında USD cinsinden işlem görür.",
  },
  EWU: {
    symbol: 'EWU',
    name: 'iShares MSCI United Kingdom ETF (İngiltere FTSE)',
    category: 'Dünya ETF',
    description:
      "İngiltere'nin önde gelen büyük şirketlerini (AstraZeneca, Shell, HSBC vb.) takip eden borsa yatırım fonudur. ABD borsasında USD cinsinden işlem görür.",
  },
  EWJ: {
    symbol: 'EWJ',
    name: 'iShares MSCI Japan ETF (Japonya Nikkei/MSCI)',
    category: 'Dünya ETF',
    description:
      'Japonya borsasındaki büyük şirketleri (Toyota, Sony, Mitsubishi vb.) takip eden borsa yatırım fonudur. ABD borsasında USD cinsinden işlem görür.',
  },

  // Emtia & Altın
  SLV: {
    symbol: 'SLV',
    name: 'iShares Silver Trust (Gümüş ETF)',
    category: 'Emtia ETF',
    description:
      'Fiziksel gümüş fiyatını takip eden borsa yatırım fonudur. ABD borsasında USD cinsinden işlem görür.',
  },
  USO: {
    symbol: 'USO',
    name: 'United States Oil Fund (Ham Petrol ETF)',
    category: 'Emtia ETF',
    description:
      'WTI ham petrol vadeli fiyat hareketlerini takip eden emtia borsa yatırım fonudur. ABD borsasında USD cinsinden işlem görür.',
  },
  XAUUSD: {
    symbol: 'XAUUSD',
    name: 'Ons Altın (31.10g • PAXG 7/24)',
    category: 'Altın',
    description:
      '1 troy ons (31,1035 gram) saf altının USD cinsinden fiyatıdır. Binance PAXGUSDT üzerinden 7/24 canlı takip edilir.',
  },
  XAUTRY_GR: {
    symbol: 'XAUTRY_GR',
    name: 'Gram Altın (Has Altın / TRY)',
    category: 'Altın',
    description:
      '1 gram has altının Türk Lirası cinsinden canlı fiyatıdır. Ons altın ve USD/TRY kuru üzerinden 7/24 otomatik hesaplanır.',
  },

  // ABD Hisseleri & Endeks ETF
  AAPL: {
    symbol: 'AAPL',
    name: 'Apple Inc.',
    category: 'ABD Hisse',
    description:
      'iPhone, Mac ve dijital hizmet ekosistemiyle dünyanın en büyük tüketici teknolojisi şirketlerinden biridir. Nasdaq borsasında USD ile işlem görür.',
  },
  NVDA: {
    symbol: 'NVDA',
    name: 'NVIDIA Corporation',
    category: 'ABD Hisse',
    description:
      'Yapay zekâ veri merkezleri ve grafik işlemcilerde (GPU) küresel lider ABD teknoloji şirketidir.',
  },
  MSFT: {
    symbol: 'MSFT',
    name: 'Microsoft Corporation',
    category: 'ABD Hisse',
    description:
      'Azure bulut bilişim, kurumsal yazılım ve yapay zekâ çözümleri sunan küresel ABD teknoloji devidir.',
  },
  TSLA: {
    symbol: 'TSLA',
    name: 'Tesla, Inc.',
    category: 'ABD Hisse',
    description:
      'Elektrikli araç, enerji depolama sistemleri ve otonom sürüş teknolojileri geliştiren ABD şirketidir.',
  },
  SPY: {
    symbol: 'SPY',
    name: 'SPDR S&P 500 ETF Trust',
    category: 'ABD Endeks ETF',
    description:
      "ABD'nin en büyük 500 halka açık şirketini kapsayan S&P 500 endeksini takip eden borsa yatırım fonudur.",
  },
  QQQ: {
    symbol: 'QQQ',
    name: 'Invesco QQQ Trust (Nasdaq 100)',
    category: 'ABD Endeks ETF',
    description:
      'Nasdaq borsasındaki finans dışı en büyük 100 teknoloji ve büyüme şirketini takip eden borsa yatırım fonudur.',
  },

  // BIST 16 Hisse
  'THYAO.IS': {
    symbol: 'THYAO.IS',
    name: 'Türk Hava Yolları (Havacılık)',
    category: 'BIST',
    description:
      "Türkiye'nin bayrak taşıyıcı havayolu şirketidir; küresel yolcu ve hava kargo taşımacılığı sektöründe faaliyet gösterir.",
  },
  'ASELS.IS': {
    symbol: 'ASELS.IS',
    name: 'Aselsan (Savunma Sanayii)',
    category: 'BIST',
    description:
      "Türkiye'nin önde gelen savunma elektroniği şirketidir; radar, haberleşme ve aviyonik sistemler geliştirir.",
  },
  'GARAN.IS': {
    symbol: 'GARAN.IS',
    name: 'Garanti BBVA (Bankacılık)',
    category: 'BIST',
    description:
      "Türkiye'nin en büyük özel bankalarından biridir; bireysel, ticari ve kurumsal bankacılık hizmetleri sunar.",
  },
  'BIMAS.IS': {
    symbol: 'BIMAS.IS',
    name: 'BİM Birleşik Mağazalar (Perakende)',
    category: 'BIST',
    description:
      'Yüksek indirimli gıda ve temel tüketim perakendeciliği alanında yaygın mağaza ağına sahip BIST şirketidir.',
  },
  'KCHOL.IS': {
    symbol: 'KCHOL.IS',
    name: 'Koç Holding (Holding)',
    category: 'BIST',
    description:
      "Enerji, otomotiv, dayanıklı tüketim ve finans sektörlerinde faaliyet gösteren Türkiye'nin en büyük sanayi holdingidir.",
  },
  'AKBNK.IS': {
    symbol: 'AKBNK.IS',
    name: 'Akbank (Bankacılık)',
    category: 'BIST',
    description:
      "Dijital bankacılık, kurumsal finansman ve hazine ürünleriyle öne çıkan Türkiye'nin köklü özel bankalarındandır.",
  },
  'EREGL.IS': {
    symbol: 'EREGL.IS',
    name: 'Ereğli Demir ve Çelik (Demir-Çelik)',
    category: 'BIST',
    description:
      "Türkiye'nin en büyük entegre yassı çelik üreticisidir; otomotiv, beyaz eşya ve sanayiye hammadde sağlar.",
  },
  'TUPRS.IS': {
    symbol: 'TUPRS.IS',
    name: 'Tüpraş (Enerji & Rafineri)',
    category: 'BIST',
    description:
      "Türkiye'nin en büyük petrol rafineri şirketidir; akaryakıt üretimi ve sürdürülebilir enerji dönüşüm yatırımları yürütür.",
  },
  'SISE.IS': {
    symbol: 'SISE.IS',
    name: 'Şişecam (Cam & Kimya)',
    category: 'BIST',
    description:
      'Düzcam, cam ev eşyası, cam ambalaj ve soda külü üretiminde küresel ölçekte faaliyet gösteren sanayi kuruluşudur.',
  },
  'SAHOL.IS': {
    symbol: 'SAHOL.IS',
    name: 'Sabancı Holding (Holding)',
    category: 'BIST',
    description:
      'Bankacılık, enerji, yapı malzemeleri ve dijital teknolojiler alanlarında iştirakleri bulunan büyük Türk holdingidir.',
  },
  'ISCTR.IS': {
    symbol: 'ISCTR.IS',
    name: 'Türkiye İş Bankası (Bankacılık)',
    category: 'BIST',
    description:
      "Geniş şube ve iştirak ağıyla Türkiye'nin en büyük özel bankalarından biridir; ticari ve bireysel bankacılık sunar.",
  },
  'YKBNK.IS': {
    symbol: 'YKBNK.IS',
    name: 'Yapı Kredi Bankası (Bankacılık)',
    category: 'BIST',
    description:
      'Ödeme sistemleri, kredi kartları ve kurumsal finansman alanlarında güçlü konuma sahip özel mevduat bankasıdır.',
  },
  'FROTO.IS': {
    symbol: 'FROTO.IS',
    name: 'Ford Otosan (Otomotiv)',
    category: 'BIST',
    description:
      "Avrupa'nın önde gelen ticari araç üretim merkezlerinden biri olan, yüksek ihracat odaklı otomotiv şirketidir.",
  },
  'TCELL.IS': {
    symbol: 'TCELL.IS',
    name: 'Turkcell (Telekomünikasyon)',
    category: 'BIST',
    description:
      "Türkiye'nin lider mobil iletişim, fiber internet, veri merkezi ve dijital servis operatörüdür.",
  },
  'SASA.IS': {
    symbol: 'SASA.IS',
    name: 'SASA Polyester (Kimya & Polyester)',
    category: 'BIST',
    description:
      'Polyester elyaf, filament iplik ve petrokimya ara ürünleri üreten büyük ölçekli sanayi şirketidir.',
  },
  'PGSUS.IS': {
    symbol: 'PGSUS.IS',
    name: 'Pegasus Hava Taşımacılığı (Havacılık)',
    category: 'BIST',
    description:
      'Düşük maliyetli iş modeliyle yurt içi ve yurt dışı tarifeli seferler düzenleyen havayolu şirketidir.',
  },

  // Kripto
  BTCUSDT: {
    symbol: 'BTCUSDT',
    name: 'Bitcoin (BTC)',
    category: 'Kripto',
    description:
      'Piyasa değeri en yüksek merkeziyetsiz kripto paradır; sınırlı arzıyla dijital değer saklama aracı olarak görülür.',
  },
  BTC: {
    symbol: 'BTC',
    name: 'Bitcoin (BTC)',
    category: 'Kripto',
    description:
      'Piyasa değeri en yüksek merkeziyetsiz kripto paradır; sınırlı arzıyla dijital değer saklama aracı olarak görülür.',
  },
  ETHUSDT: {
    symbol: 'ETHUSDT',
    name: 'Ethereum (ETH)',
    category: 'Kripto',
    description:
      'Akıllı sözleşmeler ve merkeziyetsiz finans (DeFi) ekosisteminin temel blokzincir ağı ve yerel kripto varlığıdır.',
  },
  ETH: {
    symbol: 'ETH',
    name: 'Ethereum (ETH)',
    category: 'Kripto',
    description:
      'Akıllı sözleşmeler ve merkeziyetsiz finans (DeFi) ekosisteminin temel blokzincir ağı ve yerel kripto varlığıdır.',
  },
  SOLUSDT: {
    symbol: 'SOLUSDT',
    name: 'Solana (SOL)',
    category: 'Kripto',
    description:
      'Yüksek işlem hızı ve düşük işlem ücretleriyle öne çıkan akıllı sözleşme blokzincirinin yerel kripto varlığıdır.',
  },
  SOL: {
    symbol: 'SOL',
    name: 'Solana (SOL)',
    category: 'Kripto',
    description:
      'Yüksek işlem hızı ve düşük işlem ücretleriyle öne çıkan akıllı sözleşme blokzincirinin yerel kripto varlığıdır.',
  },
  XRPUSDT: {
    symbol: 'XRPUSDT',
    name: 'Ripple (XRP)',
    category: 'Kripto',
    description:
      'Hızlı ve düşük maliyetli sınır ötesi ödeme transferleri için tasarlanmış XRP Ledger ağının dijital varlığıdır.',
  },
  XRP: {
    symbol: 'XRP',
    name: 'Ripple (XRP)',
    category: 'Kripto',
    description:
      'Hızlı ve düşük maliyetli sınır ötesi ödeme transferleri için tasarlanmış XRP Ledger ağının dijital varlığıdır.',
  },

  // TEFAS Fonları (10 fon)
  AFT: {
    symbol: 'AFT',
    name: 'Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu',
    category: 'TEFAS Fon',
    description:
      'Yabancı Hisse Fonu — Yapay zekâ, bulut bilişim ve yarı iletken gibi küresel yeni teknoloji şirketlerine yatırım yapar.',
  },
  YAY: {
    symbol: 'YAY',
    name: 'Yapı Kredi Portföy Yabancı Teknoloji Hisse Fonu',
    category: 'TEFAS Fon',
    description:
      'Yabancı Hisse Fonu — Ağırlıklı olarak ABD teknoloji devleri ve Nasdaq hisselerinden oluşan portföye yatırım yapar.',
  },
  MAC: {
    symbol: 'MAC',
    name: 'Marmara Capital Portföy Hisse Senedi Fonu',
    category: 'TEFAS Fon',
    description:
      'BIST Hisse Fonu — Temel analiz odaklı değer yatırımı stratejisiyle Borsa İstanbul hisselerine yatırım yapar.',
  },
  TCD: {
    symbol: 'TCD',
    name: 'Tacirler Portföy Değişken Fon',
    category: 'TEFAS Fon',
    description:
      'Değişken Fon — Piyasa koşullarına göre BIST hisseleri, türev araçlar ve sabit getirili enstrümanlar arasında aktif dağılım yapar.',
  },
  IIH: {
    symbol: 'IIH',
    name: 'İstanbul Portföy Üçüncü Hisse Senedi Fonu',
    category: 'TEFAS Fon',
    description:
      'BIST Hisse Fonu — Büyüme potansiyeli yüksek seçili Borsa İstanbul şirketlerinin hisselerine yoğunlaşır.',
  },
  NNF: {
    symbol: 'NNF',
    name: 'Hedef Portföy Birinci Hisse Senedi Fonu',
    category: 'TEFAS Fon',
    description:
      'BIST Hisse Fonu — Aktif hisse seçimiyle Borsa İstanbul endeksinin üzerinde getiri hedefleyen yerli hisse fonudur.',
  },
  PPN: {
    symbol: 'PPN',
    name: 'Nurol Portföy Para Piyasası Fonu',
    category: 'TEFAS Fon',
    description:
      'Para Piyasası Fonu — Kısa vadeli mevduat, ters repo ve borçlanma araçlarıyla düşük riskli günlük TL getirisi hedefler.',
  },
  TI1: {
    symbol: 'TI1',
    name: 'İş Portföy Para Piyasası Fonu',
    category: 'TEFAS Fon',
    description:
      'Para Piyasası Fonu — Yüksek likiditeli kısa vadeli TL para piyasası araçlarına yatırım yaparak istikrarlı getiri sunar.',
  },
  TCA: {
    symbol: 'TCA',
    name: 'Ziraat Portföy Altın Katılım Fonu',
    category: 'TEFAS Fon',
    description:
      'Altın Fonu — Faizsiz katılım ilkelerine uygun olarak altın ve altına dayalı sermaye piyasası araçlarına yatırım yapar.',
  },
  AFA: {
    symbol: 'AFA',
    name: 'Ak Portföy Amerika Yabancı Hisse Senedi Fonu',
    category: 'TEFAS Fon',
    description:
      'Yabancı Hisse Fonu — ABD borsalarındaki büyük ölçekli lider şirketlerin hisselerine TL üzerinden yatırım imkânı sunar.',
  },

  // Faiz Kasaları
  VAULT_USD: {
    symbol: 'VAULT_USD',
    name: 'USD Vadeli Faiz Kasası',
    category: 'Faiz Kasası',
    description:
      'Dolar cinsinden nakit bakiyeye günlük bileşik faiz işleyen, düşük riskli sanal mevduat ve getiri kasasıdır.',
  },
  VAULT_TRY: {
    symbol: 'VAULT_TRY',
    name: 'TRY Vadeli Faiz Kasası',
    category: 'Faiz Kasası',
    description:
      'Türk Lirası cinsinden yüksek yıllık faiz oranıyla günlük bileşik getiri üreten sanal vadeli mevduat kasasıdır.',
  },
};

const ASSET_TYPE_META: Record<string, { category: string; buildDesc: (title: string) => string }> = {
  TEFAS_FUND: {
    category: 'TEFAS Fon',
    buildDesc: (title) =>
      `${title}, TEFAS platformunda işlem gören ve Türk Lirası cinsinden fiyatlanan bir yatırım fonudur.`,
  },
  BIST_STOCK: {
    category: 'BIST',
    buildDesc: (title) =>
      `${title}, Borsa İstanbul'da (BIST) Türk Lirası cinsinden işlem gören halka açık şirket hissesidir.`,
  },
  US_STOCK: {
    category: 'ABD Hisse',
    buildDesc: (title) =>
      `${title}, ABD borsalarında USD cinsinden işlem gören hisse senedi veya borsa yatırım fonudur.`,
  },
  WORLD_STOCK: {
    category: 'Dünya ETF',
    buildDesc: (title) =>
      `${title}, küresel hisse senedi piyasalarına erişim sağlayan uluslararası hisse veya borsa yatırım fonudur.`,
  },
  CRYPTO_SPOT: {
    category: 'Kripto',
    buildDesc: (title) =>
      `${title}, kripto para piyasasında 7/24 işlem gören dijital varlıktır.`,
  },
  OPTION: {
    category: 'Kripto 15m',
    buildDesc: (title) =>
      `${title}, 15 dakikalık kısa vadeli yön tahminine dayalı kripto opsiyon kontratıdır.`,
  },
  GOLD: {
    category: 'Altın',
    buildDesc: (title) =>
      `${title}, canlı altın fiyatını takip eden değerli metal yatırım aracıdır.`,
  },
  COMMODITY: {
    category: 'Emtia',
    buildDesc: (title) =>
      `${title}, uluslararası emtia fiyatlarını takip eden yatırım aracı veya borsa yatırım fonudur.`,
  },
  INTEREST: {
    category: 'Faiz Kasası',
    buildDesc: (title) =>
      `${title}, nakit bakiyeye günlük bileşik getiri sağlayan sanal vadeli faiz kasasıdır.`,
  },
};

function inferAssetType(normSymbol: string, assetType?: string): string | undefined {
  if (assetType) return assetType.toUpperCase();
  if (normSymbol.endsWith('.IS')) return 'BIST_STOCK';
  if (normSymbol.endsWith('USDT')) return 'CRYPTO_SPOT';
  if (normSymbol.startsWith('VAULT_') || normSymbol.includes('FAIZ') || normSymbol.includes('FAİZ')) {
    return 'INTEREST';
  }
  return undefined;
}

export function getAssetInfo(
  symbol: string,
  assetType?: string,
  displayName?: string,
): AssetInfo {
  const raw = (symbol ?? '').trim();
  const norm = raw.toUpperCase();

  if (ASSET_INFO_MAP[norm]) {
    return ASSET_INFO_MAP[norm];
  }

  if (norm.startsWith('USD FAIZ') || norm.startsWith('USD FAİZ')) {
    return ASSET_INFO_MAP.VAULT_USD;
  }
  if (norm.startsWith('TRY FAIZ') || norm.startsWith('TRY FAİZ')) {
    return ASSET_INFO_MAP.VAULT_TRY;
  }

  if (!norm.endsWith('.IS') && ASSET_INFO_MAP[`${norm}.IS`]) {
    return ASSET_INFO_MAP[`${norm}.IS`];
  }

  const resolvedType = inferAssetType(norm, assetType);
  const title = (displayName ?? '').trim() || raw || 'Bilinmeyen Varlık';
  const meta = resolvedType ? ASSET_TYPE_META[resolvedType] : undefined;

  if (meta) {
    return {
      symbol: raw || norm,
      name: title,
      category: meta.category,
      description: meta.buildDesc(title),
    };
  }

  return {
    symbol: raw || norm,
    name: title,
    category: 'Varlık',
    description: `${title}, çoklu varlık portföyünde izlenen finansal yatırım aracıdır.`,
  };
}
