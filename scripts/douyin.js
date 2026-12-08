/* 抖音解析脚本 v2（云端维护，App 只下载执行）
   入口：window.__MMY_PARSE__ = function(ctx) -> JSON {title,author,cover,videoUrl}
   v3：在 v2 基础上补作者与封面提取 */
window.__MMY_PARSE__ = function (ctx) {
  var out = { title: '', author: '', cover: '', videoUrl: '' };
  var budget = 5000;

  function isRealVideo(u) {
    if (!u) return false;
    if (u.indexOf('blob:') === 0) return false;
    if (u.indexOf('douyinstatic.com') >= 0) return false;
    if (/uuu_\d+\.mp4/.test(u)) return false;
    return (u.indexOf('douyinvod.com') >= 0) || (u.indexOf('/video/tos/') >= 0);
  }

  function dig(obj, depth) {
    if (!obj || depth > 6 || budget <= 0) return null;
    budget--;
    if (obj.aweme_detail) return obj.aweme_detail;
    if (obj.video && (obj.aweme_id || obj.awemeId)) return obj;
    if (obj.item_list && obj.item_list.length) {
      var it = obj.item_list[0];
      if (it && it.video) return it;
    }
    for (var k in obj) {
      if (!Object.prototype.hasOwnProperty.call(obj, k)) continue;
      var v = obj[k];
      if (v && typeof v === 'object') {
        var got = dig(v, depth + 1);
        if (got) return got;
      }
    }
    return null;
  }

  try {
    var item = dig(window._ROUTER_DATA, 0) || dig(window.__INITIAL_STATE__, 0);
    if (item) {
      out.title = item.desc || '';
      if (item.author && item.author.nickname) out.author = item.author.nickname;
      var vd = item.video || {};
      if (vd.cover && vd.cover.url_list && vd.cover.url_list.length) out.cover = vd.cover.url_list[0];
      var best = '', bestRes = -1, brs = vd.bit_rate || [];
      for (var i = 0; i < brs.length; i++) {
        var g = brs[i].gear_name || '';
        var ns = g.match(/\d{3,4}/g) || [];
        var res = 0;
        for (var j = 0; j < ns.length; j++) res = Math.max(res, parseInt(ns[j], 10));
        var u = brs[i].play_addr && brs[i].play_addr.url_list && brs[i].play_addr.url_list[0];
        if (isRealVideo(u) && res > bestRes) { bestRes = res; best = u; }
      }
      if (!best && vd.play_addr && vd.play_addr.url_list) {
        var p0 = vd.play_addr.url_list[0];
        if (isRealVideo(p0)) best = p0;
      }
      if (best) out.videoUrl = best.replace('/playwm/', '/play/');
    }
  } catch (e0) {}

  if (!out.videoUrl) {
    var vs = document.querySelectorAll('video');
    for (var k2 = 0; k2 < vs.length; k2++) {
      var src = vs[k2].src || vs[k2].currentSrc || '';
      if (isRealVideo(src)) { out.videoUrl = src; break; }
    }
  }

  if (!out.title) {
    var og = document.querySelector('meta[property="og:title"]');
    if (og) out.title = og.getAttribute('content') || '';
    if (!out.title) out.title = document.title || '';
  }
  out.title = (out.title || '').replace(' - 抖音', '');
  if (!out.cover) {
    var ogi = document.querySelector('meta[property="og:image"]');
    if (ogi) out.cover = ogi.getAttribute('content') || '';
  }
  if (!out.author) {
    var ua = document.querySelectorAll('[data-e2e*="user"]');
    for (var ui = 0; ui < ua.length; ui++) {
      var t = (ua[ui].innerText || '').replace(/\s+/g, ' ').trim();
      if (!t) continue;
      t = t.split('粉丝')[0].split('获赞')[0].trim();
      if (t && t.length <= 30) { out.author = t; break; }
    }
  }
  if (!out.cover) {
    var pv = document.querySelector('video');
    if (pv && pv.poster) out.cover = pv.poster;
  }  return JSON.stringify(out);
};