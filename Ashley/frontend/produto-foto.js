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
  return jsxs("div", { className: "ashley-product-photo", children: [
    jsx("label", { htmlFor: id, className: "ashley-product-photo-label", children: "Foto do produto" }),
    jsx("p", { id: id + "-help", className: "ashley-product-photo-help",
      children: "JPG, PNG ou WebP, até 5 MB. A foto aparecerá no catálogo depois de salvar." }),
    jsx("input", { ref: input, id, type: "file",
      accept: ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp", onChange: select,
      "aria-describedby": id + "-help" + (error ? " " + id + "-error" : ""), "aria-invalid": !!error }),
    source
      ? jsx("img", { src: source, alt: file ? "Prévia da foto selecionada" : "Foto atual do produto",
          className: "ashley-product-photo-preview" })
      : jsx("p", { className: "ashley-product-photo-help", role: "status",
          children: removed ? "A foto atual será removida ao salvar." : "Nenhuma foto selecionada." }),
    file && jsx("p", { className: "ashley-product-photo-name", children: file.name }),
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
