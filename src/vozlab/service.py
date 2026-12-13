from __future__ import annotations

from dataclasses import replace
import uuid

from .models import BackupRequired, Snapshot, Sound, VozLabError, digest, inspect_wav
from .storage import Store


class Library:
    def __init__(self, remote, store: Store):
        self.remote = remote
        self.store = store
        self.snapshot: Snapshot = remote.read_library()

    def refresh(self) -> Snapshot:
        self.snapshot = self.remote.read_library()
        return self.snapshot

    def backup(self) -> Snapshot:
        snapshot = self.refresh()
        self.store.backup(snapshot)
        return snapshot

    def apply(self, replacements: dict[str, bytes], *, restoring=False, progress=lambda text: None) -> Snapshot:
        snapshot = self.snapshot
        if not replacements:
            raise VozLabError("No hay sonidos para reemplazar.")
        if not self.store.has_original(snapshot, list(replacements)):
            raise BackupRequired("Primero crea un backup original de los sonidos.")
        before = {}
        for name, data in replacements.items():
            if name not in snapshot.sounds:
                raise VozLabError("El sonido de destino no existe en la aspiradora: " + name)
            sound = snapshot.sounds[name]
            if not name.lower().endswith(".wav"):
                raise VozLabError("Esta versión solo reemplaza destinos WAV PCM.")
            original = self.store.original(snapshot.device, name)  # verifies backup integrity before any write
            info = inspect_wav(data, max_duration=120 if restoring else 30)
            expected_format = original.info.format if restoring and original.info else (sound.info.format if sound.info else None)
            if expected_format is None or info.format != expected_format or info.format.width != 2:
                raise VozLabError("El formato no coincide con el audio de destino: " + name)
            actual = self.remote.read_sound(name)
            if digest(actual) != sound.hash:
                raise VozLabError("Los audios cambiaron fuera del programa. Pulsa Actualizar antes de continuar.")
            before[name] = sound
            self.store.put_blob(snapshot.device, actual)
        operation = uuid.uuid4().hex
        action = "restore" if restoring else "replace"
        self.store.record(snapshot.device, action, f"{len(replacements)} sonido(s)", "pending",
                          operation=operation, before={n: s.hash for n, s in before.items()})
        attempted = []
        try:
            for i, (name, data) in enumerate(replacements.items(), 1):
                progress(f"{'Restaurando' if restoring else 'Reemplazando'} {i} de {len(replacements)} · {name}")
                attempted.append(name)
                self.remote.write_atomic(name, data, before[name].hash, before[name].mode)
        except Exception as exc:
            failures = []
            for name in reversed(attempted):
                try:
                    current = self.remote.read_sound(name)
                    if digest(current) == before[name].hash:
                        continue
                    if digest(current) != digest(replacements[name]):
                        raise VozLabError("Cambio externo durante la recuperación.")
                    self.remote.write_atomic(name, before[name].data, digest(current), before[name].mode)
                except Exception:
                    failures.append(name)
            status = "incomplete" if failures else "rolled_back"
            self.store.record(snapshot.device, action, str(exc), status, operation=operation,
                              recovery_needed=failures)
            if failures:
                raise VozLabError("Se interrumpió la operación y no se pudo recuperar todo. "
                                  "Conserva los backups locales, reconecta y restaura los sonidos afectados: " + ", ".join(failures)) from exc
            raise VozLabError("La operación falló; se recuperaron los archivos anteriores. " + str(exc)) from exc
        sounds = dict(snapshot.sounds)
        for name, data in replacements.items():
            sounds[name] = replace(before[name], data=data)
        self.snapshot = Snapshot(snapshot.device, sounds)
        self.store.record(snapshot.device, action, f"{len(replacements)} sonido(s)", "ok", operation=operation,
                          files={n: {"before": before[n].hash, "after": sounds[n].hash} for n in replacements})
        return self.snapshot

    def restore(self, name: str, progress=lambda text: None) -> Snapshot:
        original = self.store.original(self.snapshot.device, name)
        return self.apply({name: original.data}, restoring=True, progress=progress)

    def close(self):
        self.remote.close()
