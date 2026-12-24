// NAME: Licht Show
// DESCRIPTION: Passes position, next song and Spotify's analysis on to the Licht Show program on this PC.
// Praat alleen met 127.0.0.1. Stuurt geen account, sleutels of luistergeschiedenis mee.
(function lichtshow() {
  if (!Spicetify.Player?.data || !Spicetify.CosmosAsync || !Spicetify.getAudioData) return setTimeout(lichtshow, 500);

  let ws = null, tried = {};
  const idOf = uri => /^spotify:track:([A-Za-z0-9]{22})$/.exec(uri || "")?.[1];
  const send = m => {if (ws?.readyState === 1) ws.send(JSON.stringify(m));};
  const r3 = v => Math.round(v * 1000) / 1000;

  function pos() {
    const id = idOf(Spicetify.Player.data?.item?.uri);
    if (id) send({t: "pos", id, pos: Spicetify.Player.getProgress() / 1000, playing: Spicetify.Player.isPlaying()});
  }

  // Alleen wat de lichtshow nodig heeft, afgerond
  const slim = d => ({
    dur: d.track.duration, tempo: d.track.tempo, loud: d.track.loudness, sig: d.track.time_signature,
    bars: d.bars.map(b => [r3(b.start), r3(b.confidence)]),
    beats: d.beats.map(b => [r3(b.start), r3(b.confidence)]),
    sections: d.sections.map(s => [r3(s.start), r3(s.duration), r3(s.loudness), r3(s.tempo), r3(s.confidence)]),
    segments: d.segments.map(s => [r3(s.start), r3(s.confidence), r3(s.loudness_start), r3(s.loudness_max_time),
        r3(s.loudness_max),
    s.pitches.map(p => Math.round(p * 100) / 100), s.timbre.map(p => Math.round(p * 10) / 10)]),
  });

  async function analyse(uri) {
    const id = idOf(uri), now = Date.now();
    if (!id || ws?.readyState !== 1 || tried[id] === "ok" || now - (tried[id] || 0) < 60000) return;
    tried[id] = now;
    try {
      const d = await Spicetify.getAudioData(uri);
      if (!d?.track || !d.segments?.length) throw new Error(d?.message || "no analysis in the reply");
      send({t: "analyse", id, a: slim(d)});
      tried[id] = "ok";
    } catch (e) {
      send({t: "fout", id, fout: String(e?.message || e?.status || e).slice(0, 200)});
    }
  }

  // Het nummer dat speelt eerst, daarna rustig het volgende uit de wachtrij
  function look() {
    analyse(Spicetify.Player.data?.item?.uri);
    setTimeout(() => analyse(Spicetify.Queue?.nextTracks?.[0]?.contextTrack?.uri), 3000);
  }

  function connect() {
    ws = new WebSocket("ws://127.0.0.1:18974/spotify");
    ws.onopen = () => {
      tried = {};
      pos();
      look();
    };
    ws.onclose = () => setTimeout(connect, 5000);
  }

  Spicetify.Player.addEventListener("songchange", () => {
    pos();
    look();
  });
  Spicetify.Player.addEventListener("onplaypause", () => setTimeout(pos, 50));
  setInterval(pos, 1000);
  setInterval(look, 20000);
  connect();
})();
