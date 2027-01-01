# `selectors.py`

The nodes that choose samples and isotopes, and the Temp Node.

---

## Constants

| Name | Value |
|------|-------|
| `NO_PARTICLES` | `ParticleTable.from_dicts([])` |

## Classes

### `SharesParticles`

Lets a sample node send the same particles to every node it feeds.

Filtering makes a copy of every particle. Without sharing, each figure
connected to the node triggered the same work and kept its own copy.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_share_particles` | `(self, key, sources, collect)` | The node's particles, worked out only when something changed. |
| `_particle_sources` | `(self, samples)` | The particle lists that hold *samples*: the batch, or one list each. |
| `isotopes_left` | `(self)` | The chosen isotopes without those that were taken out of the project since. |
| `_filter` | `(self, particles)` | The particles holding a chosen isotope, with only those isotopes. |

### `OwnDilutions`

Lets a sample node use other dilutions than the samples' own.

The dilution of a sample is set in Tools → Dilution Factor or when
exporting, and every node uses it. A node can be given another one, which
changes nothing outside the node and is kept until the sample's own
dilution is changed.

Attributes:
    own_dilutions (dict[str, list[float]]): Sample to the node's dilution
        and the sample's own dilution at that time.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_concentration_meta` | `(self, sample)` | A listed sample's volume and the dilution this node uses for it. |

### `SampleSelectorNode` *(extends `SharesParticles, OwnDilutions, WorkflowNode`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `process_data` | `(self, input_data)` |  |
| `_member_means` | `(self, sample)` | Mean signal of each isotope of one source sample, from the batch or the main window. |
| `get_output_data` | `(self)` |  |
| `_count_particles` | `(self, members)` | Particles of the chosen samples before the isotope filter. |
| `_get_particles` | `(self)` |  |
| `_sample_data` | `(self)` |  |
| `configure` | `(self, parent_window)` | Open the dialog; arrow steps apply at once and Cancel restores the starting selection. |
| `_restore` | `(self, before, applied)` | Put back the selection the dialog started from, after live steps were applied. |
| `_apply_selection` | `(self, selection)` | Store a dialog selection on the node and tell the connected nodes. |

### `MultipleSampleSelectorNode` *(extends `SharesParticles, OwnDilutions, WorkflowNode`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `process_data` | `(self, input_data)` |  |
| `_member_means` | `(self, sample)` | Mean signal of each isotope of one source sample, from the batch or the main window. |
| `get_output_data` | `(self)` |  |
| `_count_particles` | `(self, samples)` | Particles of the chosen samples before the isotope filter. |
| `_labelled` | `(self, particles, name, measured, **extra)` | One sample's filtered particles under the name they are plotted as. |
| `_raw_particles` | `(self, samples)` | Unfiltered particles of each sample, reading a batch only once. |
| `configure` | `(self, parent_window)` |  |

### `TempPassThroughNode` *(extends `WorkflowNode`)*

Neutral single-input, single-output relay.

Created by "Create Temp Node" (Manage Connections) to hold a fan-out's
sinks in place while the user swaps in a new upstream node — passes its
input straight through unchanged. Deliberately kept single-input, with
no configuration or merge logic of its own: any real multi-source
combining need already has a home in a `supports_multi_input` node
(e.g. the Particle Filter), so this stays a plain relay rather than
becoming a second filter with its own opinions.

Holds NO data of its own — it is pure wiring, not a data bank. Anything
pulling its output reads the current upstream live (``get_output_data``),
and any value pushed into it is forwarded straight on to whatever it
feeds (``process_data`` → ``_forward``). This is what makes a source
swap behave correctly: reconnect a different upstream and the plots
behind the temp update to the new source instead of showing a cached
copy of the old one, and no second copy of the particle data is kept
alive by the temp.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `_forward` | `(self, data)` | Push a value straight on to every node this temp feeds. |
| `process_data` | `(self, input_data)` |  |
| `get_output_data` | `(self)` |  |
