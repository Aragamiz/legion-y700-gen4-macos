// SPDX-License-Identifier: BSD-2-Clause-Patent
import SwiftUI

struct ShortcutButton<Content: View>: View {
    @ObservedObject var model: KeyboardState
    let shortcut: Shortcut
    @ViewBuilder let content: () -> Content
    @GestureState private var holding = false

    var body: some View {
        Group {
            if shortcut.isHold {
                content().contentShape(Rectangle())
                    .background(holding ? Color.accentColor.opacity(0.28) : .clear, in: RoundedRectangle(cornerRadius: 9))
                    .simultaneousGesture(DragGesture(minimumDistance: 0).updating($holding) { value, held, _ in
                        held = hypot(value.translation.width, value.translation.height) < 20
                    })
                    .onChange(of: holding) { _, pressed in
                        if pressed { model.shortcutDown?(shortcut) }
                        else { model.shortcutUp?(shortcut.id) }
                    }
                    .onDisappear { model.shortcutUp?(shortcut.id) }
                    .accessibilityAddTraits(.isButton)
            } else {
                Button { model.shortcutDown?(shortcut) } label: { content().contentShape(Rectangle()) }
            }
        }
        .buttonStyle(.plain)
        .help((shortcut.isVoice ? "豆包语音" : shortcut.name) + " · " + (shortcut.isHold ? "按住 " : "点按 ") + shortcut.description)
        .accessibilityLabel((shortcut.isHold ? "按住" : "") + shortcut.name)
    }
}

struct ShortcutPad: View {
    @ObservedObject var model: KeyboardState
    var body: some View {
        GeometryReader { geo in
            let columns = min(6, max(3, Int(geo.size.width / 128)))
            let rows = (12 + columns - 1) / columns
            let height = max(52, min(112, (geo.size.height - 16 - CGFloat(rows - 1) * 8) / CGFloat(rows)))
            ScrollView {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: columns), spacing: 8) {
                    ForEach(model.prefs.shortcuts) { item in
                        ShortcutButton(model: model, shortcut: item) {
                            VStack(spacing: 3) {
                                Text(item.name).font(.system(size: 16, weight: .medium))
                                Text((item.isHold ? "按住 " : "") + item.description)
                                    .font(.system(size: 13)).foregroundStyle(.secondary)
                            }
                            .lineLimit(1).minimumScaleFactor(0.7).padding(.horizontal, 5)
                            .frame(maxWidth: .infinity).frame(height: height)
                            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 10))
                            .overlay(RoundedRectangle(cornerRadius: 10).stroke(.primary.opacity(0.10)))
                        }
                    }
                }.padding(8)
            }.scrollBounceBehavior(.basedOnSize)
            .overlay {
                if model.prefs.shortcuts.isEmpty { Text("点上方「添加」创建快捷键") }
            }
        }
    }
}

struct ShortcutConfiguration: View {
    @ObservedObject var model: KeyboardState
    var body: some View {
        Section("豆包语音") {
            let voice = model.prefs.voiceShortcut
            HStack {
                Text((voice.isHold ? "按住说话" : "点按触发") + "   " + voice.description)
                Spacer()
                Button("配置语音…") { model.editing = voice }
            }
            Text("仅顶栏「语音」自动切换到豆包。下方按钮直接作用于当前应用。").foregroundStyle(.secondary)
        }
        Section("快捷键面板") {
            Button("添加组合快捷键…", systemImage: "plus") { model.editing = Shortcut() }
            Text("勾选可同时显示在顶栏。拖动面板上下滚动，点击箭头调整按钮顺序。").foregroundStyle(.secondary)
            ForEach(model.prefs.shortcuts) { item in
                HStack {
                    Toggle(item.name, isOn: Binding(
                        get: { model.prefs.order.contains(item.id) && !model.prefs.hidden.contains(item.id) },
                        set: { pinned in
                            var p = model.prefs
                            if pinned {
                                if !p.order.contains(item.id) { p.order.insert(item.id, at: 0) }
                                p.hidden.remove(item.id)
                            } else { p.hidden.insert(item.id) }
                            model.prefs = p
                        }
                    )).toggleStyle(.checkbox).lineLimit(1)
                    Text((item.isHold ? "按住 " : "") + item.description).foregroundStyle(.secondary)
                    Spacer()
                    Button("编辑") { model.editing = item }
                    ForEach([-1, 1], id: \.self) { delta in
                        let i = model.prefs.shortcuts.firstIndex(of: item) ?? 0
                        Button {
                            model.prefs.shortcuts.swapAt(i, i + delta)
                        } label: { Image(systemName: delta < 0 ? "chevron.up" : "chevron.down") }
                        .disabled(!model.prefs.shortcuts.indices.contains(i + delta))
                    }
                    Button(role: .destructive) { model.prefs.removeShortcut(item.id) } label: {
                        Image(systemName: "trash")
                    }.help("删除快捷键")
                }
            }
        }
    }
}
