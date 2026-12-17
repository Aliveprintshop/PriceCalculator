/* Crew Shirts landing page (Austin, 16 Dec 2026).
   One core offer for one customer: custom crew shirts for construction and
   trades crews. Built from the homepage's pieces (photos, logos, proof,
   process, guarantee) around a priced offer.

   On WordPress (page /crew-shirts/, a Custom HTML block):
     <div id="alive-crew-lp"></div>
     <script src="https://aliveprintshop.github.io/PriceCalculator/crew-lp.js?v=4"></script>
   Served from GitHub Pages, so a change here goes live without touching WordPress.

   Prices are the website's own all-inclusive prices at 48 pieces, 1-color
   front, read off the product pages on 16 Dec 2026. The card links open the
   live product page, which is always the price of record. Recheck PRODUCTS
   when prices change. Ship-by date comes live from /api/schedule. */
(function () {
  var U = 'https://aliveprintshop.com/wp-content/uploads/2026/';
  var SHOP = 'https://aliveprintshop.com/insta-price/?';
  var CONTACT = 'https://aliveprintshop.com/contact-us/';
  var PHONE = '702-685-6270';
  var REVIEWS = 'https://maps.app.goo.gl/FCgRCeiNvsqGxVJ79';
  var SCHEDULE = 'https://alive-orders.austin-662.workers.dev/api/schedule';

  var PRODUCTS = [
    { style: '5000', name: 'Heavyweight Crew Tee', brand: 'Gildan 5000', price: '8.85', note: 'Our best value. 100% cotton, holds up to the wash.', tag: 'Most popular',
      img: 'https://cdnm.sanmar.com/imglib/mresjpg/2020/f9/5000_black_flat_front.jpg', color: 'Black' },
    { style: 'CS401', name: 'Hi-Vis Safety Tee', brand: 'CornerStone ANSI 107 Class 2', price: '20.62', note: 'Safety orange with reflective tape. Your logo on the front.', tag: 'Jobsite safety',
      img: 'https://cdnm.sanmar.com/imglib/mresjpg/CS401_Orange_Flat_UC06_pg.jpg' },
    { style: 'CTK87', name: 'Carhartt Pocket Tee', brand: 'Carhartt K87', price: '25.38', note: 'The workwear classic your crew already knows.', tag: 'Crew favorite',
      img: 'https://cdnm.sanmar.com/imglib/mresjpg/2018/f12/CTK87_black_flat_front.jpg', color: 'Black' },
    { style: '18500', name: 'Heavy Hoodie', brand: 'Gildan 18500', price: '24.36', note: 'For early starts and cold mornings on site.', tag: 'Cold mornings',
      img: 'https://cdnm.sanmar.com/imglib/mresjpg/2019/f14/18500_black_flat_front.jpg', color: 'Black' }
  ];
  var LOGOS = [['unlv', 'UNLV', 'webp'], ['clark-county-school-district', 'Clark County School District', 'webp'], ['resorts-world-las-vegas', 'Resorts World Las Vegas', 'webp'],
    ['forged-4x4-1', 'Forged 4x4', 'webp'], ['gunship-helicopters', 'Gunship Helicopters', 'webp'], ['supercar-experience', 'Supercar Experience', 'webp'],
    ['lululemon', 'lululemon', 'png'], ['roberto-s-taco-shop', 'Roberto’s Taco Shop', 'webp']];

  function href(p, extra) {
    return SHOP + 'style=' + encodeURIComponent(p.style) + '&qty=48&method=sp&intent=upload' + (p.color ? '&color=' + encodeURIComponent(p.color) : '') + (extra || '') +
      '&utm_source=lp&utm_medium=web&utm_campaign=crew-shirts';
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  var CHECK = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var STAR = '<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path fill="#F5B400" d="M10 1.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L10 14.9l-5.2 2.7 1-5.8L1.6 7.7l5.8-.8z"/></svg>';

  var CSS = [
    '.acl{--b:#1B6DCE;--bd:#163f9c;--ink:#1F2430;--txt:#3E3E3F;--mut:#525c6b;--line:#dce2eb;--soft:#F4F7FB;--r:14px;font-family:"Plus Jakarta Sans",Arial,Helvetica,sans-serif;color:var(--txt);line-height:1.5;-webkit-font-smoothing:antialiased;width:100vw;position:relative;left:50%;margin-left:-50vw;background:#fff;overflow-x:hidden}',
    '.acl *{box-sizing:border-box}.acl img{max-width:100%;display:block}.acl a{text-decoration:none}',
    '.acl .w{max-width:1160px;margin:0 auto;padding:0 20px}',
    '.acl h1,.acl h2,.acl h3{color:var(--ink);font-weight:800;letter-spacing:-.02em;margin:0;line-height:1.08}',
    '.acl h2{font-size:clamp(28px,4.2vw,42px)}.acl .eb{font-size:12px;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:var(--b);margin:0 0 10px}',
    '.acl .sec{padding:64px 0}.acl .sec.soft{background:var(--soft)}.acl .lead{font-size:18px;color:var(--mut);max-width:640px;margin:12px 0 0}',
    '.acl .btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;font-weight:800;font-size:17px;border-radius:12px;padding:16px 24px;transition:.15s;cursor:pointer;border:2px solid transparent;min-height:54px}',
    '.acl .btn.p{background:var(--b);color:#fff}.acl .btn.p:hover{background:var(--bd)}.acl .btn.g{background:#fff;color:var(--b);border-color:var(--b)}.acl .btn.g:hover{background:#EEF5FD}',
    /* hero */
    '.acl .hero{position:relative;color:#fff;background:#0E1B33;overflow:hidden}.acl .hero video,.acl .hero .poster{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.42}',
    '.acl .hero:after{content:"";position:absolute;inset:0;background:linear-gradient(100deg,rgba(9,20,42,.92) 0%,rgba(9,20,42,.72) 55%,rgba(9,20,42,.35) 100%)}',
    '.acl .hero .w{position:relative;z-index:1;padding-top:72px;padding-bottom:64px;display:grid;grid-template-columns:1.25fr .9fr;gap:40px;align-items:center}',
    '.acl .hero h1{color:#fff;font-size:clamp(36px,5.6vw,62px)}.acl .hero .eb{color:#8EC2FF}.acl .hero p.sub{font-size:19px;color:#DCE6F5;margin:16px 0 0;max-width:560px}',
    '.acl .ctas{display:flex;flex-wrap:wrap;gap:12px;margin-top:26px}.acl .hero .btn.g{background:transparent;color:#fff;border-color:rgba(255,255,255,.6)}.acl .hero .btn.g:hover{background:rgba(255,255,255,.1)}',
    '.acl .facts{display:flex;flex-wrap:wrap;gap:8px 18px;margin:20px 0 0;padding:0;list-style:none;font-size:15px;color:#E6EEF9;font-weight:600}.acl .facts li{display:flex;align-items:center;gap:6px}.acl .facts svg{color:#7FD3A4}',
    '.acl .offer{background:#fff;color:var(--txt);border-radius:18px;padding:22px;box-shadow:0 18px 50px rgba(0,0,0,.35)}',
    '.acl .offer .row{display:flex;gap:14px;align-items:center}.acl .offer img{width:110px;height:110px;object-fit:contain;background:var(--soft);border-radius:12px;flex:none}',
    '.acl .offer .k{font-size:13px;font-weight:800;color:var(--b);text-transform:uppercase;letter-spacing:.08em}.acl .offer .nm{font-weight:800;color:var(--ink);font-size:17px;margin:2px 0}',
    '.acl .offer .pr{font-size:44px;font-weight:800;color:var(--ink);letter-spacing:-.03em;line-height:1}.acl .offer .pr small{font-size:15px;font-weight:700;color:var(--mut);letter-spacing:0}',
    '.acl .offer .fine{font-size:13.5px;color:var(--mut);margin:10px 0 14px}.acl .offer .btn{width:100%}',
    '.acl .offer .ship{display:flex;gap:8px;align-items:center;justify-content:center;font-size:14px;font-weight:700;color:#1E8E5A;margin-top:12px;text-align:center}',
    /* proof bar */
    '.acl .proof{border-bottom:1px solid var(--line)}.acl .proof .w{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding-top:22px;padding-bottom:22px;text-align:center}',
    '.acl .proof b{display:flex;align-items:center;justify-content:center;gap:4px;font-size:24px;color:var(--ink);font-weight:800}.acl .proof span{font-size:13.5px;color:var(--mut);font-weight:600}.acl .proof a{color:inherit}',
    'html,body{overflow-x:clip}.acl .lw{max-width:1160px;margin:0 auto;padding:0 20px 26px}.acl .logos{display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:22px 38px;padding:26px 0 0}.acl .logos img{height:34px;width:auto;filter:grayscale(1);opacity:.7}',
    /* products */
    '.acl .grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-top:32px}',
    '.acl .card{background:#fff;border:1px solid var(--line);border-radius:var(--r);overflow:hidden;display:flex;flex-direction:column;transition:.15s;color:inherit}.acl .card:hover{border-color:var(--b);box-shadow:0 10px 28px rgba(27,109,206,.12);transform:translateY(-2px)}',
    '.acl .card .im{background:var(--soft);aspect-ratio:1/1;position:relative}.acl .card .im img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;padding:14px;mix-blend-mode:multiply}',
    '.acl .card .tg{position:absolute;top:10px;left:10px;background:var(--ink);color:#fff;font-size:11.5px;font-weight:800;padding:4px 9px;border-radius:99px}',
    '.acl .card .bd{padding:16px;display:flex;flex-direction:column;gap:4px;flex:1}.acl .card .br{font-size:12.5px;color:var(--mut);font-weight:700}.acl .card h3{font-size:18px}',
    '.acl .card .nt{font-size:14px;color:var(--mut);margin:2px 0 8px;flex:1}.acl .card .pp{font-size:26px;font-weight:800;color:var(--ink);letter-spacing:-.02em}.acl .card .pp small{font-size:13px;color:var(--mut);font-weight:700;letter-spacing:0}',
    '.acl .card .go{margin-top:10px;font-weight:800;color:var(--b);font-size:15px}',
    '.acl .pnote{font-size:13.5px;color:var(--mut);margin-top:16px}',
    /* steps */
    '.acl .steps{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:30px;counter-reset:s}',
    '.acl .step{background:#fff;border:1px solid var(--line);border-radius:var(--r);padding:22px}.acl .step .n{width:40px;height:40px;border-radius:50%;background:var(--b);color:#fff;font-weight:800;display:flex;align-items:center;justify-content:center;margin-bottom:12px}',
    '.acl .step h3{font-size:19px;margin-bottom:6px}.acl .step p{margin:0;color:var(--mut);font-size:15.5px}',
    /* why (photo cards) */
    '.acl .why{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-top:30px}.acl .why .c{border-radius:var(--r);overflow:hidden;background:#fff;border:1px solid var(--line)}',
    '.acl .why .c img{width:100%;aspect-ratio:4/3;object-fit:cover}.acl .why .c div{padding:16px}.acl .why h3{font-size:17px;margin-bottom:4px}.acl .why p{margin:0;font-size:14.5px;color:var(--mut)}',
    /* kit */
    '.acl .kit{display:grid;grid-template-columns:1fr 1fr;gap:40px;align-items:center}.acl .kit img{border-radius:18px;width:100%;aspect-ratio:4/3;object-fit:contain;background:#fff;padding:18px}',
    '.acl .ladder{list-style:none;padding:0;margin:22px 0 26px;display:grid;gap:12px}.acl .ladder li{display:flex;gap:14px;align-items:flex-start;background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px}',
    '.acl .ladder b{color:var(--ink);display:block}.acl .ladder span{color:var(--mut);font-size:14.5px}.acl .ladder i{font-style:normal;font-size:12px;font-weight:800;color:var(--b);background:#EEF5FD;border-radius:99px;padding:3px 9px;flex:none;margin-top:2px}',
    /* guarantee */
    '.acl .gu{background:var(--b);color:#fff;border-radius:22px;padding:40px;display:grid;grid-template-columns:1.3fr 1fr;gap:30px;align-items:center}',
    '.acl .gu h2{color:#fff}.acl .gu p{color:#DCE9FA;font-size:17px;margin:12px 0 0}.acl .gu ul{list-style:none;margin:0;padding:0;display:grid;gap:12px}',
    '.acl .gu li{display:flex;gap:10px;align-items:center;font-weight:700;font-size:16px;background:rgba(255,255,255,.1);border-radius:12px;padding:12px 14px}',
    /* faq */
    '.acl .faq{max-width:820px;margin:28px auto 0}.acl details{border-bottom:1px solid var(--line);padding:4px 0}.acl summary{list-style:none;cursor:pointer;font-weight:800;color:var(--ink);font-size:17px;padding:16px 36px 16px 0;position:relative}',
    '.acl summary::-webkit-details-marker{display:none}.acl summary:after{content:"+";position:absolute;right:4px;top:12px;font-size:26px;color:var(--b);font-weight:600}.acl details[open] summary:after{content:"–"}',
    '.acl details p{margin:0 0 16px;color:var(--mut);font-size:16px}',
    /* final */
    '.acl .final{text-align:center}.acl .final .ctas{justify-content:center}.acl .final .lead{margin-left:auto;margin-right:auto}',
    '.acl .closed{background:#FFF6E5;border:1px solid #F2D49B;color:#7A4B00;border-radius:12px;padding:12px 16px;font-weight:700;font-size:15px;margin:22px auto 0;max-width:720px;display:none}',
    /* sticky phone bar */
    '.acl .sticky{position:fixed;left:0;right:0;bottom:0;z-index:9999;background:#fff;border-top:1px solid var(--line);box-shadow:0 -6px 20px rgba(0,0,0,.08);padding:10px 14px calc(10px + env(safe-area-inset-bottom));display:none;gap:10px;align-items:center;transform:translateY(110%);transition:transform .25s}',
    '.acl .sticky.on{transform:none}.acl .sticky .t{flex:1;font-size:13px;color:var(--mut);line-height:1.25}.acl .sticky .t b{display:block;color:var(--ink);font-size:17px}',
    '.acl .sticky .btn{min-height:48px;padding:12px 16px;font-size:15.5px}.acl .sticky .call{width:48px;padding:0;flex:none}',
    '@media(max-width:960px){.acl .hero .w{grid-template-columns:1fr;padding-top:44px;padding-bottom:40px;gap:26px}.acl .grid4,.acl .why{grid-template-columns:repeat(2,1fr)}.acl .kit,.acl .gu{grid-template-columns:1fr}}',
    '@media(max-width:640px){.acl .sec{padding:46px 0}.acl .hero p.sub{font-size:17px}.acl .ctas .btn{width:100%}.acl .proof .w{grid-template-columns:repeat(2,1fr);row-gap:16px}',
    '.acl .grid4{grid-template-columns:1fr 1fr;gap:12px}.acl .card .bd{padding:12px}.acl .card h3{font-size:15.5px}.acl .card .nt{display:none}.acl .card .pp{font-size:22px}',
    '.acl .steps,.acl .why{grid-template-columns:1fr}.acl .why .c{display:grid;grid-template-columns:120px 1fr}.acl .why .c img{height:100%;aspect-ratio:auto}',
    '.acl .gu{padding:26px 20px;border-radius:0;margin:0 -20px}.acl .logos img{height:26px}.acl .logos{gap:16px 26px}.acl .sticky{display:flex}.acl{padding-bottom:76px}',
    '.acl .offer .pr{font-size:38px}.acl .offer img{width:92px;height:92px}}'
  ].join('');

  function html() {
    var p0 = PRODUCTS[0];
    var cards = PRODUCTS.map(function (p) {
      return '<a class="card" data-ev="product_' + esc(p.style) + '" href="' + esc(href(p)) + '"><div class="im"><img loading="lazy" src="' + esc(p.img) + '" alt="' + esc(p.brand + ' ' + p.name) + '">' +
        '<span class="tg">' + esc(p.tag) + '</span></div><div class="bd"><span class="br">' + esc(p.brand) + '</span><h3>' + esc(p.name) + '</h3><p class="nt">' + esc(p.note) + '</p>' +
        '<div class="pp">$' + esc(p.price) + ' <small>/ea at 48</small></div><span class="go">Price it with your logo →</span></div></a>';
    }).join('');
    var logos = LOGOS.map(function (l) { return '<img loading="lazy" src="' + U + '12/alive-home-' + l[0] + '.' + l[2] + '" alt="' + esc(l[1]) + '">'; }).join('');
    return '' +
    '<section class="hero"><video class="poster" autoplay muted loop playsinline preload="metadata" poster="' + U + '12/alive-home-shop-highlight-poster.jpg" aria-hidden="true">' +
      '<source src="' + U + '12/alive-home-shop-highlight-tight-loop.mp4" type="video/mp4"></video>' +
      '<div class="w"><div><p class="eb">For construction &amp; trades crews</p>' +
      '<h1>Crew shirts your guys will actually wear.</h1>' +
      '<p class="sub">Your company logo on tough, comfortable work shirts. All-inclusive pricing with Free Shipping, a proof before we print, and real people who pick up the phone.</p>' +
      '<div class="ctas"><a class="btn p" data-ev="hero_price" href="' + esc(href(p0)) + '">Price my crew shirts →</a>' +
      '<a class="btn g" data-ev="hero_am" href="' + CONTACT + '">Ordering 200+? Talk to us</a></div>' +
      '<ul class="facts"><li>' + CHECK + '24-piece minimum</li><li>' + CHECK + 'Proof before we print</li><li>' + CHECK + '<span data-shipline>Ships in about 2 weeks</span></li></ul></div>' +
      '<div class="offer"><div class="row"><img src="' + esc(p0.img) + '" alt="Black heavyweight crew tee"><div><div class="k">Crew tee, your logo</div><div class="nm">Black heavyweight tee, 1-color front</div>' +
      '<div class="pr">$' + p0.price + ' <small>each at 48</small></div></div></div>' +
      '<p class="fine">All-inclusive pricing with Free Shipping. Mix sizes S–XL in your 48.</p>' +
      '<a class="btn p" data-ev="offer_price" href="' + esc(href(p0)) + '">Upload logo &amp; see my price</a>' +
      '<div class="ship">' + CHECK + '<span data-shipdate>Free Shipping to the lower 48, or pick up in North Las Vegas</span></div></div></div></section>' +

    '<section class="proof"><div class="w">' +
      '<a href="' + REVIEWS + '" target="_blank" rel="noopener"><b>4.9 ' + STAR + '</b><span>299 Google reviews</span></a>' +
      '<div><b>2008</b><span>Printing since</span></div><div><b>3M+</b><span>Items produced</span></div><div><b>25,000</b><span>Sq ft shop in Las Vegas</span></div></div>' +
      '<div class="lw"><div class="logos" aria-label="Customers">' + logos + '</div></div></section>' +

    '<section class="sec"><div class="w"><p class="eb">Pick your shirt</p><h2>Four shirts crews order most.</h2>' +
      '<p class="lead">Every price is per shirt at 48 pieces with a 1-color logo on the front. All-inclusive pricing with Free Shipping. More pieces, lower price.</p>' +
      '<div class="grid4">' + cards + '</div>' +
      '<p class="pnote">Need something else? Polos, jackets, hats, beanies and more are in the <a href="https://aliveprintshop.com/products/?c=workwear#workwear" style="color:var(--b);font-weight:700">full catalog</a>. 2XL and up cost a little more.</p></div></section>' +

    '<section class="sec soft"><div class="w"><p class="eb">How it works</p><h2>Three steps. About five minutes.</h2><div class="steps">' +
      '<div class="step"><div class="n">1</div><h3>Pick your shirt and quantity</h3><p>See your all-inclusive price right away. Mix sizes however your crew needs.</p></div>' +
      '<div class="step"><div class="n">2</div><h3>Upload your logo</h3><p>Any file works. Our art team checks it and emails you a proof. Nothing prints until you approve.</p></div>' +
      '<div class="step"><div class="n">3</div><h3>We print and ship</h3><p><span data-stepship>Printed in our Las Vegas shop and shipped free to the lower 48, or ready for pickup.</span></p></div>' +
      '</div><div class="ctas" style="justify-content:center"><a class="btn p" data-ev="steps_price" href="' + esc(href(p0)) + '">Start with the crew tee →</a></div></div></section>' +

    '<section class="sec"><div class="w"><p class="eb">Built for crews</p><h2>No headaches. Just shirts that show up right.</h2><div class="why">' +
      '<div class="c"><img loading="lazy" src="' + U + '11/puff-print-texture-macro-768x576.jpg" alt="Close-up of a raised print"><div><h3>Prints that last</h3><p>Real screen printing that holds up to sweat, sun and the wash.</p></div></div>' +
      '<div class="c"><img loading="lazy" src="' + U + '11/printed-black-tees-stacked-on-cart-768x1024.jpg" alt="Stack of matching printed black tees"><div><h3>Reorders that match</h3><p>We keep your logo on file. New hire? Reorder with one email.</p></div></div>' +
      '<div class="c"><img loading="lazy" src="' + U + '11/boxed-orders-ready-to-ship-768x1024.jpg" alt="Boxed orders ready to ship"><div><h3>On time, every time</h3><p>You see your ship date before you pay. Rush is available.</p></div></div>' +
      '<div class="c"><img loading="lazy" src="' + U + '12/alive-home-trust-people.webp" alt="The Alive Print Shop team"><div><h3>A real person</h3><p>An account manager who knows your order. Call ' + PHONE + '.</p></div></div>' +
      '</div></div></section>' +

    '<section class="sec soft"><div class="w kit"><img loading="lazy" src="' + U + '12/alive-home-flatlay-workwear.webp" alt="Workwear with custom logos">' +
      '<div><p class="eb">Start small, grow with us</p><h2>From crew tees to a full uniform.</h2>' +
      '<p class="lead">Most crews start with tees. When you are ready, we match the same logo across everything your team wears.</p><ul class="ladder">' +
      '<li><i>Start</i><div><b>Crew tees</b><span>One logo, one shirt, 24 pieces or more.</span></div></li>' +
      '<li><i>Grow</i><div><b>Uniform kit</b><span>Tees, hoodies, hats and polos that all match. Embroidery available.</span></div></li>' +
      '<li><i>Run</i><div><b>Reorders on autopilot</b><span>Same colors, same placement, every time you add to the crew.</span></div></li></ul>' +
      '<a class="btn g" data-ev="kit_am" href="' + CONTACT + '">Plan a uniform kit with us</a></div></div></section>' +

    '<section class="sec"><div class="w"><div class="gu"><div><h2>Printed right. Guaranteed.</h2><p>Every order gets a professional design review and a digital proof to approve before anything prints, so your shirts come out exactly how you approved them.</p></div>' +
      '<ul><li>' + CHECK + '100% printed right guarantee</li><li>' + CHECK + 'Proof before we print</li><li>' + CHECK + 'Artwork help included</li><li>' + CHECK + 'Free Shipping to the lower 48</li></ul></div></div></section>' +

    '<section class="sec soft"><div class="w"><p class="eb" style="text-align:center">Questions</p><h2 style="text-align:center">Before you order</h2><div class="faq">' +
      '<details open><summary>What is the minimum order?</summary><p>24 pieces per design for screen printing (12 for embroidery). The same logo on different items counts together, so 12 tees and 12 hoodies with the same front logo meet the minimum.</p></details>' +
      '<details><summary>Can I mix sizes?</summary><p>Yes. Split your quantity across any sizes. 2XL and larger cost a little more, and the product page shows the exact price per size.</p></details>' +
      '<details><summary>How fast will I get my shirts?</summary><p><span data-faqship>Standard orders are printed in about 10 business days, then shipped.</span> Need them sooner? Rush is available at checkout when the schedule allows, or call ' + PHONE + '.</p></details>' +
      '<details><summary>What does Free Shipping cover?</summary><p>Free Shipping to any address in the lower 48 states. You can also pick up for free at our shop in North Las Vegas.</p></details>' +
      '<details><summary>My logo is just a picture on my phone. Is that OK?</summary><p>Yes. Upload whatever you have. Our art team checks it and lets you know if it needs cleanup before we send your proof.</p></details>' +
      '<details><summary>We need 200+ shirts, or a full uniform program.</summary><p>For bigger orders an account manager will build your quote and keep your reorders simple. <a href="' + CONTACT + '" style="color:var(--b);font-weight:700">Tell us about your crew</a> or call ' + PHONE + '.</p></details>' +
      '</div></div></section>' +

    '<section class="sec final"><div class="w"><p class="eb">Ready when you are</p><h2>Get your crew in matching shirts.</h2>' +
      '<p class="lead">See your all-inclusive price in seconds. No account needed, nothing to pay until you check out.</p>' +
      '<div class="ctas"><a class="btn p" data-ev="final_price" href="' + esc(href(p0)) + '">Price my crew shirts →</a><a class="btn g" data-ev="final_call" href="tel:' + PHONE.replace(/-/g, '') + '">Call ' + PHONE + '</a></div>' +
      '<div class="closed" data-closed></div></div></section>' +

    '<div class="sticky" data-sticky><div class="t"><b>$' + p0.price + '/shirt</b>at 48 · Free Shipping</div>' +
      '<a class="btn g call" data-ev="sticky_call" href="tel:' + PHONE.replace(/-/g, '') + '" aria-label="Call ' + PHONE + '"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M6.6 10.8a15.1 15.1 0 006.6 6.6l2.2-2.2c.3-.3.7-.4 1-.2 1.1.4 2.3.6 3.6.6.6 0 1 .4 1 1V20c0 .6-.4 1-1 1A17 17 0 013 4c0-.6.4-1 1-1h3.5c.6 0 1 .4 1 1 0 1.3.2 2.5.6 3.6.1.3 0 .7-.2 1z"/></svg></a>' +
      '<a class="btn p" data-ev="sticky_price" href="' + esc(href(p0)) + '">Price my shirts</a></div>';
  }

  /* Ship-by date from the live production schedule: standard screen-print
     days, skipping weekends and the shop's closed dates. */
  function shipDates(root) {
    fetch(SCHEDULE).then(function (r) { return r.ok ? r.json() : null; }).then(function (s) {
      if (!s || !s.depts || !s.depts.sp) return;
      var sp = s.depts.sp, days = (sp.live && sp.live.std) || (sp.days && sp.days.std) || 10;
      var closed = {}; (s.closed_dates || []).forEach(function (d) { closed[d] = 1; });
      var key = function (d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); };
      var open = function (d) { return d.getDay() !== 0 && d.getDay() !== 6 && !closed[key(d)]; };
      var d = new Date(); d.setHours(12, 0, 0, 0); var n = 0;
      while (n < days) { d.setDate(d.getDate() + 1); if (open(d)) n++; }
      var when = d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
      var set = function (sel, txt) { var el = root.querySelector(sel); if (el) el.textContent = txt; };
      set('[data-shipline]', 'Order today, ships by ' + when);
      set('[data-shipdate]', 'Order today, ships by ' + when + ' · Free Shipping');
      set('[data-stepship]', 'Printed in our Las Vegas shop in about ' + days + ' business days, then shipped free to the lower 48 or ready for pickup. Order today and it ships by ' + when + '.');
      set('[data-faqship]', 'Right now standard orders ship in about ' + days + ' business days (order today, ships by ' + when + '). FedEx Ground then takes 1–5 days depending on where you are.');
      /* A shop closure in the next 3 weeks: say so plainly. */
      var t = new Date(); t.setHours(12, 0, 0, 0); var first = null, last = null;
      for (var i = 0; i < 21; i++) { var x = new Date(t); x.setDate(t.getDate() + i); if (closed[key(x)] && x.getDay() !== 0 && x.getDay() !== 6) { if (!first) first = new Date(x); last = new Date(x); } }
      if (first) {
        var f = function (q) { return q.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }); };
        var c = root.querySelector('[data-closed]');
        if (c) { c.textContent = 'Heads up: our shop is closed ' + f(first) + (+last !== +first ? ' – ' + f(last) : '') + '. Order soon to get in the schedule.'; c.style.display = 'block'; }
      }
    }).catch(function () {});
  }

  function track(root) {
    root.addEventListener('click', function (e) {
      var a = e.target.closest('[data-ev]'); if (!a) return;
      var ev = a.getAttribute('data-ev');
      try { window.dataLayer = window.dataLayer || []; window.dataLayer.push({ event: 'lp_click', lp: 'crew-shirts', cta: ev }); } catch (x) {}
      try { if (window.fbq && /price|product/.test(ev)) window.fbq('track', 'ViewContent', { content_name: 'crew-shirts ' + ev }); } catch (x) {}
    });
  }

  function sticky(root) {
    var bar = root.querySelector('[data-sticky]'), hero = root.querySelector('.hero');
    if (!bar || !hero || !('IntersectionObserver' in window)) { if (bar) bar.classList.add('on'); return; }
    new IntersectionObserver(function (es) { bar.classList.toggle('on', !es[0].isIntersecting); }, { threshold: 0.05 }).observe(hero);
  }

  function mount(root) {
    if (!root || root.getAttribute('data-acl')) return; root.setAttribute('data-acl', '1');
    if (!document.getElementById('acl-css')) { var st = document.createElement('style'); st.id = 'acl-css'; st.textContent = CSS; document.head.appendChild(st); }
    root.className = (root.className ? root.className + ' ' : '') + 'acl';
    root.innerHTML = html();
    var v = root.querySelector('video');
    if (v && window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) { v.removeAttribute('autoplay'); v.pause && v.pause(); }
    shipDates(root); track(root); sticky(root);
    try { window.dataLayer = window.dataLayer || []; window.dataLayer.push({ event: 'lp_view', lp: 'crew-shirts' }); } catch (x) {}
  }
  function boot() { var els = document.querySelectorAll('#alive-crew-lp,[data-alive-crew-lp]'); for (var i = 0; i < els.length; i++) mount(els[i]); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
