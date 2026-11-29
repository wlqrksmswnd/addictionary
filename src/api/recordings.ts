import { Platform } from 'react-native';
import { Directory, File, Paths } from 'expo-file-system';

/**
 * 발음 검사 녹음을 앱 문서 폴더에 보관 — 기록 상세(SessionDetail)에서 다시 듣고 구간 재생하려고.
 * 녹음 원본은 캐시 폴더라 OS가 지울 수 있다. 웹은 blob 주소라 보관하지 않는다(새로고침하면 사라짐).
 */
const dir = () => new Directory(Paths.document, 'recordings');

export function keepRecording(uri: string | null, id: string): string | null {
  if (!uri || Platform.OS === 'web') return uri;
  try {
    const folder = dir();
    if (!folder.exists) folder.create({ intermediates: true, idempotent: true });
    const src = new File(uri);
    const dest = new File(folder, `${id}.${src.extension.replace('.', '') || 'm4a'}`);
    if (dest.exists) dest.delete();
    src.copy(dest);
    return dest.uri;
  } catch (e) {
    console.warn('[recordings] 녹음 보관 실패, 원본 주소 사용:', e);
    return uri;
  }
}

export function recordingExists(uri: string | null | undefined) {
  if (!uri) return false;
  if (Platform.OS === 'web') return uri.startsWith('blob:') || uri.startsWith('data:');
  try {
    return new File(uri).exists;
  } catch {
    return false;
  }
}

export function clearRecordings() {
  if (Platform.OS === 'web') return;
  try {
    const folder = dir();
    if (folder.exists) folder.delete();
  } catch {
    // 이미 없음
  }
}
