# Music player licence and notices

These notices apply only to the TFMX music player, `erbe2/audio/tfmx.py`.

## Licence

`tfmx.py` is a Python translation of the game-specific TFMX renderer (`TfmxAudioRenderer.cs`) of the C# Das Erbe 2
port, which is distributed under the GNU General Public License, version 3. The music player is therefore
distributed under GPL version 3 as well; the full text is in `GPL-3.0.txt`.

## LibTfmxAudioDecoder and the NostalgicPlayer C# port

The renderer is a modified translation of [LibTfmxAudioDecoder](https://github.com/mschwendt/libtfmxaudiodecoder)
by Michael Schwendt and its C# port in [NostalgicPlayer](https://github.com/neumatho/NostalgicPlayer) by Thomas
Neumann. It implements only the subset used by this game's music module.

The translated behaviour corresponds to these NostalgicPlayer C# files:

- `Source/Ports/LibTfmxAudioDecoder/Chris/Macro.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Modulation.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Pattern.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Sequencer.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/TfmxDecoder.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Containers/Admin.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Containers/Pattern.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Containers/PlayerInfo.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Containers/Track.cs`
- `Source/Ports/LibTfmxAudioDecoder/Chris/Containers/VoiceVars.cs`
- `Source/Agents/Players/Tfmx/Tables.cs`

Those files port the LibTfmxAudioDecoder sources `src/Chris/Macro.cpp`, `src/Chris/Modulation.cpp`,
`src/Chris/Pattern.cpp`, `src/Chris/Sequencer.cpp`, `src/Chris/TFMXDecoder.cpp` and `src/Chris/TFMXDecoder.h`.
NostalgicPlayer's `Source/Agents/Players/Tfmx/TfmxWorker.cs` was the integration reference.

LibTfmxAudioDecoder's source notices permit redistribution and modification under GNU GPL version 2 or any later
version; the C# port selected version 3. The GPLv2 text is in `LibTfmxAudioDecoder-GPL-2.0.txt`.

NostalgicPlayer's own integration code is distributed under the following MIT licence; the decoder derivation
above keeps its separate GPL-2.0-or-later provenance.

MIT License

Copyright (c) 2023 Thomas Neumann

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## jammy

The Amiga sound behaviour (Paula channels and the A500 output filter) was informed by
[jammy](https://github.com/jimshawx/jammy).

License and Copyright

Copyright © 2020-2021 James Shaw

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
