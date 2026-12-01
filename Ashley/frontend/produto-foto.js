/* Foto de capa no mesmo cadastro do produto, sem envio antes de Salvar. */
const AshleyProductPhotoLimit = 5 * 1024 * 1024;

async function AshleySaveProduct(data) {
  const { foto_arquivo, foto_erro, url_imagem, ...fields } = data;
  if (foto_erro) throw Error(foto_erro);
  if (foto_arquivo) {
    const encoded = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1]);
      reader.onerror = () => reject(Error("Não foi possível ler a foto. Selecione o arquivo novamente."));
      reader.onabort = () => reject(Error("A leitura da foto foi interrompida. Tente novamente."));
      reader.readAsDataURL(foto_arquivo);
    });
    fields.foto = { conteudo_base64: encoded };
  }
  return j("/api/produtos", fields);
}

function AshleyCameraIcon() {
  return P.jsxs("svg", {
    className: "ashley-product-photo-camera",
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 2,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    focusable: "false",
    "aria-hidden": "true",
    children: [
      P.jsx("path", { d: "M14.5 4h-5L8 6H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-3l-1.5-2Z" }),
      P.jsx("circle", { cx: 12, cy: 13, r: 3 })
    ]
  });
}

function AshleyProductPhoto({ file, current, removed, error, onChange, onRemove, onRestore }) {
  const [preview, setPreview] = _.useState("");
  const input = _.useRef(null);
  const id = _.useId();
  _.useEffect(() => {
    if (!file) {
      setPreview("");
      if (input.current) input.current.value = "";
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const source = file ? preview : removed ? "" : current;
  const select = event => {
    const chosen = event.target.files?.[0];
    if (!chosen) return;
    let problem = "";
    if (!chosen.size) problem = "A foto está vazia. Selecione outro arquivo.";
    else if (chosen.size > AshleyProductPhotoLimit) problem = "A foto deve ter até 5 MB. Escolha uma menor.";
    else if (chosen.type
      ? !["image/jpeg", "image/png", "image/webp"].includes(chosen.type)
      : !/\.(jpe?g|png|webp)$/i.test(chosen.name)) {
      problem = "Formato não aceito. Selecione uma foto JPG, PNG ou WebP.";
    }
    if (problem) {
      event.target.value = "";
      onChange(null, problem);
    } else onChange(chosen, "");
  };
  const jsx = P.jsx, jsxs = P.jsxs;
  const hasCurrent = current && !removed;
  const action = file || hasCurrent ? "Trocar foto" : "Adicionar foto";
  const detail = file
    ? file.name
    : hasCurrent
      ? "Selecione outra imagem para substituir a atual."
      : "Escolha uma imagem JPG, PNG ou WebP.";
  return jsxs("div", { className: "ashley-product-photo", children: [
    jsx("span", { id: id + "-label", className: "ashley-product-photo-label", children: "Foto do produto" }),
    jsx("p", { id: id + "-help", className: "ashley-product-photo-help",
      children: "JPG, PNG ou WebP, até 5 MB. A foto aparecerá no catálogo depois de salvar." }),
    jsx("input", { ref: input, id, type: "file", className: "ashley-product-photo-input",
      accept: ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp", onChange: select,
      "aria-labelledby": id + "-label " + id + "-action",
      "aria-describedby": id + "-help" + (error ? " " + id + "-error" : ""), "aria-invalid": !!error }),
    jsxs("label", { htmlFor: id, className: "ashley-product-photo-picker", children: [
      jsx("span", { className: "ashley-product-photo-icon", children: jsx(AshleyCameraIcon, {}) }),
      jsxs("span", { className: "ashley-product-photo-copy", children: [
        jsx("strong", { id: id + "-action", className: "ashley-product-photo-title", children: action }),
        jsx("span", { className: "ashley-product-photo-detail", children: detail })
      ] }),
      jsx("span", { className: "ashley-product-photo-cta", "aria-hidden": "true", children: "Escolher arquivo" })
    ] }),
    source
      ? jsx("img", { src: source, alt: file ? "Prévia da foto selecionada" : "Foto atual do produto",
          className: "ashley-product-photo-preview" })
      : jsx("p", { className: "ashley-product-photo-help", role: "status",
          children: removed ? "A foto atual será removida ao salvar." : "Nenhuma foto selecionada." }),
    error && jsx("p", { id: id + "-error", role: "alert", className: "ashley-product-photo-error", children: error }),
    jsxs("div", { className: "ashley-product-photo-actions", children: [
      (file || current && !removed) && jsx("button", { type: "button", className: "btn-secondary",
        onClick: () => { if (input.current) input.current.value = ""; onRemove(); }, children: "Remover foto" }),
      removed && current && jsx("button", { type: "button", className: "btn-secondary",
        onClick: onRestore, children: "Manter foto atual" }),
      error && jsx("button", { type: "button", className: "btn-secondary",
        onClick: () => onChange(null, ""), children: "Limpar seleção" })
    ] })
  ] });
}
