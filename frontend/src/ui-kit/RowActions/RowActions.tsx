"use client";

import DeleteOutline from "@mui/icons-material/DeleteOutlineOutlined";
import EditOutlined from "@mui/icons-material/EditOutlined";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";

/** Edit and delete buttons of a table row; ``what`` names the row for screen readers. */
export function RowActions({
  what,
  onEdit,
  onDelete,
  deleteBlocked,
}: {
  what: string;
  onEdit: () => void;
  onDelete: () => void;
  /** Why the row cannot be deleted now; the button stays visible but off. */
  deleteBlocked?: string;
}) {
  return (
    <>
      <Tooltip title="Edit">
        <IconButton size="small" aria-label={`Edit ${what}`} onClick={onEdit}>
          <EditOutlined fontSize="small" />
        </IconButton>
      </Tooltip>
      <Tooltip title={deleteBlocked ?? "Delete"}>
        <span>
          <IconButton size="small" aria-label={`Delete ${what}`} onClick={onDelete} disabled={Boolean(deleteBlocked)}>
            <DeleteOutline fontSize="small" />
          </IconButton>
        </span>
      </Tooltip>
    </>
  );
}
